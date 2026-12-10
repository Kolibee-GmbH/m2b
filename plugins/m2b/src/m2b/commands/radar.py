"""``radar`` (the view), ``radar list / add / close / reopen / edit / due / held / sources / checked``."""

from __future__ import annotations

import argparse
import dataclasses
import datetime
import json
import sys
import time
from collections.abc import Mapping, Sequence
from pathlib import Path, PurePath
from typing import Any

from m2b import cockpit_counts, launcher, proposals
from m2b.calendar.base import CalendarError, CalendarNotConfigured, local_midnight
from m2b.commands import Context, ProblemError, UsageError
from m2b.commands.backends import (
    TASKS_BUDGET_SECONDS,
    configured_calendar,
    configured_store,
    configured_tasks,
    short_calendar,
)
from m2b.commands.calendar import event_json
from m2b.commands.output import iso, print_json
from m2b.commands.settings import CLAUDE_CODE_VARIABLE
from m2b.commands.times import parse_day
from m2b.config.errors import ConfigError
from m2b.config.machine import MachineConfig, load_machine_config
from m2b.config.store_settings import require_store_writable
from m2b.curate.model import MODEL_RUNNER_VARIABLE
from m2b.glean import COMMITMENT
from m2b.handed_in import form_problem
from m2b.notes.characters import with_unseen_written_out
from m2b.notes.frontmatter import FROM_PROPOSAL, KIND, KIND_WORKLOG, Note, NoteFormatError, parse_time, read_created
from m2b.notes.layout import INBOX, MEMORY, MEMORY_INDEX
from m2b.notes.memory_index import Topic, TopicBlock, split_topics
from m2b.proposals import ProposalsError
from m2b.radar import (
    bitbucket,
    cockpit,
    entries,
    from_session,
    pending,
    pulls,
    sessions,
    sweep_chain,
    sweep_run,
    task_link,
    view,
)
from m2b.radar.entries import ASK, CONFIRMED, PROMISE, QUOTED, WAIT, Entry, EntryExistsError, Radar, RadarError
from m2b.radar.sources import (
    BUILT_IN,
    FIRST_LOOK_DAYS,
    SOURCES_FILE,
    TURNED_OFF,
    Cursor,
    Source,
    Sources,
    SourcesError,
    tools_missing,
)
from m2b.repository_places import REPOSITORY_LINE
from m2b.session_remotes import address_of
from m2b.store.base import Store, StoreError
from m2b.tasks.base import Tasks, TasksError
from m2b.todos import due_by_today
from m2b.topic_match import names_topic_in_path, project_place

NONE = "none"
NOW = "now"
# How much of the question a waiting session asked one line of `m2b radar` shows.
QUESTION_SHOWN = 120


def _store(context: Context) -> Store:
    return configured_store(load_machine_config(context.machine), context.machine)


def _tasks(context: Context) -> Tasks | None:
    """The task list, or None where it cannot be opened: the radar works without it, and its tasks
    wait for the next read."""
    try:
        config = load_machine_config(context.machine)
        # Settling writes entries and tasks: never into a store of a newer format.
        require_store_writable(configured_store(config, context.machine))
        return configured_tasks(config, context.machine)
    except (TasksError, ConfigError, StoreError):
        return None


def _settle(store: Store, context: Context) -> None:
    """Before the radar is read: the tasks ticked or dropped close their entries, and a promise with a
    day that has no task yet gets one."""
    tasks = _tasks(context)
    if tasks is not None:
        task_link.settle(store, tasks)


def _refuse_inside_claude_code(context: Context, what: str) -> None:
    """The owner's yes and a close come from the owner, never from a session's Bash, whose every command
    Claude Code starts with ``CLAUDECODE`` set: a session could otherwise close what it was told to."""
    if context.environ.get(CLAUDE_CODE_VARIABLE):
        raise UsageError(f"{what} is refused inside Claude Code; run it in a terminal of your own")


LIST_TITLES = ((PROMISE, "You promised"), (ASK, "Waits on you"), (WAIT, "You wait on"))


def radar_view(arguments: argparse.Namespace, context: Context) -> int:
    """The open entries in three lists per topic, then the sources not read and why; with ``--day`` the
    JSON holds the day too (``_day_json``), which the Cockpit draws on top."""
    if arguments.day and not arguments.json:
        raise UsageError("--day goes with --json")
    config = load_machine_config(context.machine)
    store = configured_store(config, context.machine)
    _settle(store, context)
    radar = Radar(store)
    today = parse_day(arguments.today, "--today") if arguments.today else datetime.date.today()
    waiting = (
        sessions.waiting_sessions(context.machine.state_dir, [config.executables.get("claude", "claude")])
        if config.radar.sessions
        else sessions.WaitingSessions([], True, [])
    )
    try:
        sources = Sources(store)
        listed = sources.listed()
        cursors = {source.slug: sources.cursor(source.slug) for source in listed or []}
        problems = sources.problems()
    except SourcesError as error:
        raise ProblemError(str(error)) from error
    blocks = split_topics(_distillate(store)).blocks
    topics = [block.topic for block in blocks]
    home = context.environ.get("HOME")
    placed = [(_topic_of(session.folder, topics, home), session) for session in waiting.sessions]
    found = _pull_requests(config)
    placed_pulls = [
        (_topic_of_repository(pull.addresses, blocks), pull, review_requested)
        for _, read in found
        for review_requested, listed_pulls in ((True, read.review_requested), (False, read.authored))
        for pull in listed_pulls
    ]
    shown = view.build(
        radar.entries(), listed, cursors, today, topic=arguments.topic, sessions=placed, pulls=placed_pulls
    )
    if not config.radar.sessions:
        shown.not_read.append(view.NotRead("sessions", TURNED_OFF))
    elif not waiting.checked:
        shown.not_read.append(view.NotRead("sessions", view.SESSIONS_NOT_CHECKED))
    shown.not_read.extend(view.NotRead(source, read.not_read) for source, read in found if read.not_read is not None)
    _name_unreadable(radar)
    _name_problems(problems + waiting.unreadable)
    held = _pending_or_named(store)
    now = datetime.datetime.now(datetime.timezone.utc)
    if arguments.json:
        answer = {
            "topics": [
                {
                    "topic": topic.topic,
                    **{
                        kind: [
                            {**entry_json(one.entry), "not_checked": list(one.not_checked)} for one in topic.lists[kind]
                        ]
                        for kind, _ in LIST_TITLES
                    },
                    "sessions": [_session_json(session, now) for session in topic.sessions],
                    "pull_requests": {
                        "review_requested": [_pull_json(pull, today) for pull in topic.review_requested],
                        "authored": [_pull_json(pull, today) for pull in topic.authored],
                    },
                }
                for topic in shown.topics
            ],
            "not_read": [{"source": item.source, "reason": item.reason} for item in shown.not_read],
            "pending": [item.as_json() for item in held],
            "sources": [_source_state_json(source, cursors.get(source.slug)) for source in listed or []],
            **({"day": _day_json(config, context, today, radar.entries())} if arguments.day else {}),
        }
        # Last, after the day's task list and calendar: as close to the moment the answer is read as it can be.
        answer["sweep"] = sweep_chain.sweep_state(context.machine)
        if arguments.day and not arguments.topic:
            answer = cockpit.with_last_good(
                answer, cockpit.read_kept(context.machine), datetime.datetime.now().astimezone()
            )
        print_json(answer)
        if arguments.day and not arguments.topic:
            cockpit.keep(context.machine, answer, datetime.datetime.now(datetime.timezone.utc))
            # The tab asks with --opened once an opening, not for the reads that follow while it stays.
            if arguments.opened:
                cockpit_counts.write_event(context.machine, cockpit_counts.OPENED, datetime.datetime.now())
        return 0
    if not shown.topics:
        print("Nothing open on the radar.")
    for topic in shown.topics:
        print(topic.topic or "No topic")
        for kind, title in LIST_TITLES:
            more = _more_lines(topic, kind, now)
            if topic.lists[kind] or more:
                print(f"  {title}")
                for one in topic.lists[kind]:
                    print(f"    {_line(one)}")
                for line in more:
                    print(f"    {line}")
    if shown.not_read:
        print(f"Sources not read: {_not_read_text(shown.not_read)}")
    for source in listed or []:
        for line in _source_state_lines(source, cursors.get(source.slug)):
            print(line)
    if held:
        waits = "waits" if len(held) == 1 else "wait"
        print(f"{len(held)} found by a sweep {waits} for your yes: m2b radar pending")
    return 0


def _source_state_json(source: Source, cursor: Cursor | None) -> dict[str, Any]:
    cursor = cursor or Cursor()
    return {
        "slug": source.slug,
        "name": source.name,
        "read_until": iso(cursor.read_until),
        "more": cursor.more,
        "failed": cursor.failed,
        "off": source.off,
        "refused": source.refused,
        "tools_missing": tools_missing(source, cursor),
        "gaps": [{"from": iso(gap.start), "until": iso(gap.until), "reason": gap.reason} for gap in cursor.gaps],
    }


def _source_state_lines(source: Source, cursor: Cursor | None) -> list[str]:
    """A source with how far it was read, then each window it could not read; nothing more for one read whole."""
    cursor = cursor or Cursor()
    if source.off:
        return [f"{source.slug}: {TURNED_OFF}"]
    when = _minute(cursor.read_until) if cursor.read_until else "never read"
    lines = [f"{source.slug}: read until {when}" if cursor.read_until else f"{source.slug}: {when}"]
    missing = tools_missing(source, cursor)
    if missing is not None:
        lines.append(f"{source.slug}: {missing}")
    lines += [f"  not read from {_minute(gap.start)} to {_minute(gap.until)}: {gap.reason}" for gap in cursor.gaps]
    return lines


def _minute(value: datetime.datetime) -> str:
    return value.strftime("%Y-%m-%d %H:%M")


def _pending_or_named(store: Store) -> list[pending.Item]:
    """The pending items; where the list cannot be read, none, and why on standard error."""
    try:
        return pending.Pending(store).items()
    except pending.PendingError as error:
        print(f"m2b: {error}", file=sys.stderr)
        return []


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


def _more_lines(topic: view.TopicView, kind: str, now: datetime.datetime) -> list[str]:
    """What a list shows after its entries: the waiting sessions and the pull requests for a review
    under "Waits on you", the owner's own pull requests under "You wait on"."""
    if kind == ASK:
        return [_session_line(session, now) for session in topic.sessions] + [
            _pull_line(pull, "waits on your review" + _among(pull)) for pull in topic.review_requested
        ]
    if kind == WAIT:
        return [
            _pull_line(pull, "your pull request, open" + (", draft" if pull.draft else "")) for pull in topic.authored
        ]
    return []


def _pull_line(pull: pulls.PullRequest, what: str) -> str:
    """`pull request acme/export#12  Add the CSV export: waits on your review`"""
    return f"pull request {pull.repository}#{pull.number}  {_one_line(pull.title)}: {what}"


def _among(pull: pulls.PullRequest) -> str:
    """` (9 reviewers, 2 approved)` where the source says that others were asked as well: a review
    asked of nine waits on the owner less than one asked of him alone."""
    if pull.reviewers is None or pull.reviewers < 2:
        return ""
    return f" ({pull.reviewers} reviewers{f', {pull.approved} approved' if pull.approved else ''})"


def _pull_requests(config: MachineConfig) -> list[tuple[str, pulls.PullRequests]]:
    """What each source of pull requests gave, by the source's name: GitHub, and a Bitbucket Data Center
    where one is set up."""
    found = [(pulls.GITHUB, pulls.pull_requests([config.executables.get("gh", "gh")], config.radar.github))]
    radar = config.radar
    from_bitbucket = bitbucket.pull_requests(radar.bitbucket_url, radar.bitbucket_token_command, radar.bitbucket)
    if from_bitbucket is not None:
        found.append((bitbucket.BITBUCKET, from_bitbucket))
    return found


NO_CALENDAR = cockpit.NO_CALENDAR


def _day_json(
    config: MachineConfig, context: Context, today: datetime.date, open_entries: list[Entry]
) -> dict[str, Any]:
    """The day as the Cockpit shows it: the owner's tasks due by it, the earliest first, each with whether
    it is overdue; its events; the open waits whose follow-up day came. A task list or a calendar that
    cannot be read gives none and why, and leaves the rest standing: "could not look" is never "nothing"."""
    now = datetime.datetime.now().astimezone()
    moment = now if today == now.date() else local_midnight(today)
    try:
        # Within a budget, as the calendar below: the Cockpit waits for this answer.
        tasks = configured_tasks(config, context.machine, TASKS_BUDGET_SECONDS)
        tasks.check_reachable()
        due = [
            {"id": task.id, "title": task.title, "due": iso(task.due), "overdue": overdue}
            for task, overdue in due_by_today(tasks.items(), moment)
        ]
        tasks_not_read = None
    except (TasksError, ConfigError, StoreError) as error:
        due, tasks_not_read = [], with_unseen_written_out(str(error))
    try:
        events = [
            event_json(event) for event in configured_calendar(short_calendar(config)).events_on_days(today, today)
        ]
        events_not_read = None
    except CalendarNotConfigured:
        events, events_not_read = [], NO_CALENDAR
    except CalendarError as error:
        events, events_not_read = [], with_unseen_written_out(str(error))
    follow_ups = sorted(
        (
            entry
            for entry in open_entries
            if entry.kind == WAIT and entry.follow_up is not None and entry.follow_up <= today
        ),
        key=lambda entry: (entry.follow_up or today, entry.id),
    )
    return {
        "date": today.isoformat(),
        "tasks": due,
        "tasks_not_read": tasks_not_read,
        "events": events,
        "events_not_read": events_not_read,
        "follow_ups": [
            {
                "id": entry.id,
                "who": entry.who,
                "text": entry.text,
                "follow_up": iso(entry.follow_up),
                "topic": entry.topic,
            }
            for entry in follow_ups
        ],
    }


def _pull_json(pull: pulls.PullRequest, today: datetime.date) -> dict[str, Any]:
    return {
        "older": pulls.is_older(pull, today),
        "source": pull.source,
        "repository": pull.repository,
        "number": pull.number,
        "title": pull.title,
        "url": pull.url,
        "author": pull.author,
        "updated": iso(pull.updated),
        "draft": pull.draft,
        "reviewers": pull.reviewers,
        "approved": pull.approved,
    }


def _topic_of_repository(addresses: Sequence[str], blocks: list[TopicBlock]) -> str | None:
    """The first topic whose repository line names one of the repository's addresses, as a project topic does."""
    wanted = {address_of(address) for address in addresses}
    for block in blocks:
        for line in block.text.split("\n"):
            found = REPOSITORY_LINE.match(line)
            if found is not None and address_of(found.group("address")) in wanted:
                return block.topic.name
    return None


def _session_json(session: sessions.SessionRecord, now: datetime.datetime) -> dict[str, Any]:
    return {
        "session": session.session,
        "folder": session.folder,
        "status": session.status,
        "waiting_for": session.waiting_for,
        "since": iso(session.since),
        "minutes": _minutes(session, now),
        "question": session.answer if session.ends_in_question else None,
        "pane": session.pane,
    }


def _session_line(session: sessions.SessionRecord, now: datetime.datetime) -> str:
    """`session 0f6a3c1e  acme-export: waits on a permission prompt, for 2 h`, or what it asked."""
    place = PurePath(session.folder).name if session.folder else "a session"
    age = _age(_minutes(session, now))
    if session.status == sessions.WAITING:
        what = f"{_waits_on(session.waiting_for)}, for {age}"
    else:
        what = f'asked, {age} ago: "{_one_line(session.answer)[-QUESTION_SHOWN:]}"'
    return f"session {session.session[:8]}  {place}: {what}"


def _minutes(session: sessions.SessionRecord, now: datetime.datetime) -> int:
    return max(0, int((now - session.since).total_seconds() // 60))


def _age(minutes: int) -> str:
    if minutes < 60:
        return f"{minutes} min"
    if minutes < 48 * 60:
        return f"{minutes // 60} h"
    return f"{minutes // (24 * 60)} days"


# What a session waits on, in the words of a line: Claude Code names six.
WAITING_FOR = {
    "permission prompt": "waits on a permission prompt",
    "input needed": "needs your input",
    "dialog open": "waits on an open dialog",
    "goal proposal": "waits on a goal it proposed",
    "sandbox request": "waits on a sandbox request",
    "worker request": "waits on a worker's request",
}


def _waits_on(waiting_for: str | None) -> str:
    if waiting_for is None:
        return "waits on you"
    return WAITING_FOR.get(waiting_for, f"waits: {waiting_for}")


def _one_line(text: str) -> str:
    return " ".join(text.split())


def _topic_of(folder: str | None, topics: list[Topic], home: str | None) -> str | None:
    """The first topic the session's folder names, as a session started there is given it."""
    if folder is None:
        return None
    place = project_place(Path(folder), home)
    return next((topic.name for topic in topics if names_topic_in_path(topic, place)), None)


def _distillate(store: Store) -> str:
    try:
        return store.read_bytes(f"{MEMORY}/{MEMORY_INDEX}").decode("utf-8")
    except FileNotFoundError:
        return ""


def _not_read_text(items: list[view.NotRead]) -> str:
    if len(items) == 1 and items[0].reason == view.NOT_SET_UP:
        return f"{view.NOT_SET_UP} ({SOURCES_FILE} names none)"
    return ", ".join(f"{item.source} ({item.reason})" for item in items)


def radar_sources(arguments: argparse.Namespace, context: Context) -> int:
    """The sources the owner's list names, with their cursors, and the built-in ones."""
    store = _store(context)
    listed, rows = _sources_and_cursors(Sources(store))
    if arguments.json:
        print_json(_sources_json(store, listed, rows, _now()))
        return 0
    if not listed:
        print(f"no source is set up: {SOURCES_FILE} names none")
    for source, cursor in rows:
        outgoing = "" if source.outgoing else ", nothing goes out"
        refused = f"  not read: {source.refused}" if source.refused else ""
        missing = tools_missing(source, cursor)
        needs = f"  {missing}" if missing is not None else ""
        read_until = iso(cursor.read_until) or "never"
        print(f"{source.slug}  ({source.name}{outgoing})  read until {read_until}{refused}{needs}")
    print(f"built in: {', '.join(BUILT_IN)}")
    return 0


def radar_sweep(arguments: argparse.Namespace, context: Context) -> int:
    """What a sweep starts from, in one answer: the time now, the sources with their cursors and the
    waits to hold against their source. The skill loads it with its text, so a sweep with nothing new
    spends no model request on asking for it. With ``--run`` it starts one fenced sweep run instead."""
    if sum((arguments.run, arguments.chain, arguments.detach)) > 1:
        raise UsageError("--run, --chain and --detach each start a sweep; give one")
    if arguments.detach:
        _refuse_in_a_sweep_run(context, "starting a sweep")
        start = sweep_chain.start_detached(context.machine, context.environ)
        print(start.message)
        return 0
    if arguments.run:
        return _run_a_sweep(context)
    if arguments.chain:
        return _run_a_chain(context)
    store = _store(context)
    listed, rows = _sources_and_cursors(Sources(store))
    listed = _stopped_in_this_chain(context, listed)
    by_slug = {source.slug: source for source in listed or []}
    rows = [(by_slug.get(source.slug, source), cursor) for source, cursor in rows]
    _settle(store, context)
    radar = Radar(store)
    found = radar.due(datetime.date.today())
    _name_unreadable(radar)
    now = _now()
    print_json(
        {"now": iso(now), **_sources_json(store, listed, rows, now), "due": [entry_json(entry) for entry in found]}
    )
    return 0


def _refuse_in_a_sweep_run(context: Context, what: str) -> None:
    """A sweep run's skill may run every ``m2b radar`` command; one that writes is refused there, so
    the run adds only through its tool, with the check of the words and the limit per session."""
    if context.environ.get(sweep_run.SWEEP_RUN_VARIABLE) == "1":
        raise ProblemError(f"{what} is refused in a sweep run; a sweep adds and closes through the radar tool")


def _run_a_sweep(context: Context) -> int:
    """One fenced sweep run in the foreground, and one line on how it ended."""
    _refuse_in_a_sweep_run(context, "starting a sweep run")
    config = load_machine_config(context.machine)
    try:
        listed = Sources(configured_store(config, context.machine)).listed() or []
    except SourcesError as error:
        raise ProblemError(str(error)) from error
    executable = context.environ.get(MODEL_RUNNER_VARIABLE) or config.executables.get("claude", "claude")
    command = sweep_run.sweep_command(
        executable, launcher.PLUGIN_ROOT, listed, sweep_run.MODEL, sweep_run.MAX_TURNS, sweep_run.MAX_BUDGET_USD
    )
    keep = config.radar.keep_sweep_transcripts
    if not keep:
        sweep_run.remove_old_transcripts(context.machine, context.environ, datetime.datetime.now().astimezone())
    run = sweep_run.run_sweep(command, context.machine, context.environ)
    if run.error is None and run.session is not None and not keep:
        sweep_run.remove_transcript(context.machine, context.environ, run.session)
    if run.error:
        raise ProblemError(_run_line(run))
    print(_run_line(run))
    return 0


def _stopped_in_this_chain(context: Context, listed: list[Source] | None) -> list[Source] | None:
    """In a run of a sweep's chain, the sources the driver stopped, refused with its reason."""
    if listed is None or context.environ.get(sweep_run.SWEEP_RUN_VARIABLE) != "1":
        return listed
    try:
        stopped = json.loads(context.environ.get(sweep_chain.STOPPED_VARIABLE) or "{}")
    except ValueError:
        stopped = {}
    if not isinstance(stopped, dict):
        return listed
    return [
        dataclasses.replace(source, refused=f"stopped in this sweep: {stopped[source.slug]}")
        if source.refused is None and isinstance(stopped.get(source.slug), str)
        else source
        for source in listed
    ]


def _run_a_chain(context: Context) -> int:
    """Fenced runs one after another until every source is read to its moment, a line for how it ended."""
    _refuse_in_a_sweep_run(context, "starting a sweep's chain")
    config = load_machine_config(context.machine)
    store = configured_store(config, context.machine)
    executable = context.environ.get(MODEL_RUNNER_VARIABLE) or config.executables.get("claude", "claude")

    def run_one(
        command: Sequence[str], environ: Mapping[str, str], timeout: float, pass_fds: Sequence[int]
    ) -> sweep_run.SweepRun:
        run = sweep_run.run_sweep(command, context.machine, environ, timeout, pass_fds)
        print(_run_line(run), flush=True)
        return run

    def now() -> datetime.datetime:
        return datetime.datetime.now().astimezone().replace(microsecond=0)

    try:
        end = sweep_chain.run_chain(
            store,
            context.machine,
            context.environ,
            executable,
            run_one,
            time.monotonic,
            now,
            keep_transcripts=config.radar.keep_sweep_transcripts,
        )
    except sweep_chain.ChainRunningError as error:
        raise ProblemError(f"{error}; {sweep_chain.progress_file(context.machine)} shows how it goes") from error
    except SourcesError as error:
        raise ProblemError(str(error)) from error
    stopped = "".join(f"; {slug} stopped: {why}" for slug, why in end.stopped.items())
    line = f"sweep {end.state} after {end.runs} run{'s' if end.runs != 1 else ''}{stopped}"
    if end.state == sweep_chain.FAILED:
        raise ProblemError(f"{line}: {end.reason}")
    print(line + (f": {end.reason}" if end.reason else ""))
    return 0


def _run_line(run: sweep_run.SweepRun) -> str:
    turns = f", {run.turns} turns" if run.turns is not None else ""
    cost = f", {run.cost_usd:.2f} USD at the API price" if run.cost_usd is not None else ""
    denied = f"; denied: {', '.join(run.denials)}" if run.denials else ""
    outcome = f"failed: {run.error}" if run.error else "swept"
    return f"{outcome} in {run.seconds:.0f} s{turns}{cost}{denied}"


def _sources_and_cursors(sources: Sources) -> tuple[list[Source] | None, list[tuple[Source, Cursor]]]:
    try:
        listed = sources.listed()
        rows = [(source, sources.cursor(source.slug)) for source in listed or []]
        problems = sources.problems()
    except SourcesError as error:
        raise ProblemError(str(error)) from error
    _name_problems(problems)
    return listed, rows


def _now() -> datetime.datetime:
    return datetime.datetime.now().astimezone().replace(microsecond=0)


def _sources_json(
    store: Store, listed: list[Source] | None, rows: list[tuple[Source, Cursor]], now: datetime.datetime
) -> dict[str, Any]:
    """The sources as JSON, with ``file``, where the owner's list is or is to be written, so a session
    that writes it with the owner needs no other way to find the store. Each source says where a sweep
    starts reading it, ``read_from`` and ``outgoing_from``: its cursors, or ``FIRST_LOOK_DAYS`` back."""
    first_look = now - datetime.timedelta(days=FIRST_LOOK_DAYS)
    return {
        "file": str(store.path(SOURCES_FILE)),
        "sources": [
            {
                "slug": source.slug,
                "name": source.name,
                "text": source.text,
                "outgoing": source.outgoing,
                "tools": list(source.tools),
                "refused": source.refused,
                "tools_missing": tools_missing(source, cursor),
                "read_until": iso(cursor.read_until),
                "outgoing_until": iso(cursor.outgoing_until),
                "read_from": iso(cursor.read_until or first_look),
                # Never later than the source's own start: an answer the owner sent after the oldest item
                # read must be read, however long the source rested.
                "outgoing_from": iso(cursor.outgoing_until or min(first_look, cursor.read_until or first_look)),
                "gaps": [
                    {"from": iso(gap.start), "until": iso(gap.until), "reason": gap.reason} for gap in cursor.gaps
                ],
            }
            for source, cursor in rows
        ],
        "not_set_up": not listed,
        "built_in": list(BUILT_IN),
    }


def radar_checked(arguments: argparse.Namespace, context: Context) -> int:
    """Moves the cursors of one or more sources forward to the same times; a time earlier than the one
    a cursor holds leaves it where it is. A source the list does not name moves none of them. With
    ``--show`` the radar follows, so a sweep ends in one call that cannot show the sources unread."""
    if arguments.gap is not None or arguments.gap_done is not None:
        return _source_gap(arguments, context)
    if arguments.reason is not None:
        raise UsageError("--reason goes with --gap")
    if arguments.failed is not None:
        if arguments.until is not None or arguments.outgoing_until is not None or arguments.more:
            raise UsageError("--failed goes alone: a source that could not be read moves no time")
        return _source_failed(arguments, context)
    if arguments.until is None:
        raise UsageError("--until is needed: the time up to which the source was read, or --failed")
    if arguments.more < 0:
        raise UsageError("--more is how many items wait for the next reading, 0 or more")
    store = _store(context)
    require_store_writable(store)
    until = _time_or_now(arguments.until, "--until")
    outgoing = (
        _time_or_now(arguments.outgoing_until, "--outgoing-until") if arguments.outgoing_until is not None else None
    )
    try:
        moved = Sources(store).check_all(arguments.source, until, outgoing, arguments.more)
    except ValueError as error:
        raise UsageError(str(error)) from error
    except SourcesError as error:
        raise ProblemError(str(error)) from error
    for name, stayed in moved:
        for line in stayed:
            print(f"m2b: {name}: {line}, later than the time given; a cursor only moves forward", file=sys.stderr)
    if arguments.show:
        return radar_view(arguments, context)
    return 0


def _source_gap(arguments: argparse.Namespace, context: Context) -> int:
    """Keeps a window a reading could not read beside a source's cursor, or removes the one read again."""
    others = (arguments.until, arguments.outgoing_until, arguments.failed)
    if any(value is not None for value in others) or arguments.more or (arguments.gap and arguments.gap_done):
        raise UsageError("--gap and --gap-done each go alone, for one source: a window moves no time")
    if len(arguments.source) != 1:
        raise UsageError("--gap and --gap-done name one source")
    window = arguments.gap or arguments.gap_done
    option = "--gap" if arguments.gap is not None else "--gap-done"
    start, until = (_time(value, option) for value in window)
    store = _store(context)
    require_store_writable(store)
    sources = Sources(store)
    try:
        if arguments.gap is not None:
            sources.gap(arguments.source[0], start, until, arguments.reason or "")
        else:
            sources.gap_done(arguments.source[0], start, until)
    except ValueError as error:
        raise UsageError(str(error)) from error
    except SourcesError as error:
        raise ProblemError(str(error)) from error
    if arguments.show:
        return radar_view(arguments, context)
    return 0


def _source_failed(arguments: argparse.Namespace, context: Context) -> int:
    store = _store(context)
    require_store_writable(store)
    sources = Sources(store)
    names = list(dict.fromkeys(arguments.source))
    try:
        # Every name first, as a reading does: a name the list lacks writes none of them.
        for name in names:
            sources.require_listed(name)
            sources.cursor(name)
        for name in names:
            sources.fail(name, arguments.failed)
    except ValueError as error:
        raise UsageError(str(error)) from error
    except SourcesError as error:
        raise ProblemError(str(error)) from error
    if arguments.show:
        return radar_view(arguments, context)
    return 0


# A call is a few hundred characters; the command reads no more than this.
FROM_SESSION_INPUT = 64 * 1024


def radar_from_session(arguments: argparse.Namespace, context: Context) -> int:
    """One call of a session's tool, read as JSON from standard input: an entry added or closed."""
    config = load_machine_config(context.machine)
    store = configured_store(config, context.machine)
    written = sys.stdin.buffer.read(FROM_SESSION_INPUT + 1)
    try:
        if len(written) > FROM_SESSION_INPUT:
            raise ValueError("longer than a call")
        raw = json.loads(written.decode("utf-8"))
    except (ValueError, RecursionError) as error:
        raise UsageError("m2b radar from-session reads one JSON object from standard input") from error
    if config.radar.add:
        require_store_writable(store)
    topics = tuple(block.topic.name for block in split_topics(_distillate(store)).blocks)
    now = datetime.datetime.now().astimezone().replace(microsecond=0)
    try:
        action, done = from_session.take(store, config, context.machine, context.environ, raw, now, topics)
    except from_session.FromSessionError as error:
        raise ProblemError(str(error)) from error
    if action == "close":
        print(f"closed {done.entry_id}")
    elif done.pending is not None:
        print(f"{done.pending} {done.entry_id}")
    else:
        print(f"added {done.entry_id}" if done.is_new else f"exists as {done.entry_id}; nothing added")
    return 0


def radar_list(arguments: argparse.Namespace, context: Context) -> int:
    store = _store(context)
    _settle(store, context)
    radar = Radar(store)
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
    _refuse_in_a_sweep_run(context, "adding an entry with a command")
    if arguments.confirmed:
        _refuse_inside_claude_code(context, "an entry with your yes (--confirmed)")
    if arguments.quote is None and not arguments.confirmed:
        raise UsageError("an entry stands on --quote, the words as written, or on your yes with --confirmed")
    if arguments.same_as is not None and arguments.new:
        raise UsageError("--same-as and --new exclude each other")
    store = _store(context)
    require_store_writable(store)
    if arguments.capture is not None:
        source, at = _from_capture(store, arguments.capture, arguments)
    else:
        if arguments.source is None or arguments.at is None:
            raise UsageError("an entry names --source and --at, where and when its words were written, or --capture")
        if arguments.source == CAPTURE_SOURCE:
            raise UsageError(
                "an entry from a capture is added with --capture, which checks the capture holds its words"
            )
        _check_source(store, arguments.source)
        source, at = arguments.source, _time(arguments.at, "--at")
    entry = Entry(
        id="",
        kind=arguments.kind,
        who=arguments.who,
        text=arguments.text,
        source=source,
        at=at,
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
    tasks = _tasks(context)
    if tasks is not None:
        task_link.link(store, tasks, Radar(store).get(added.id))
    if arguments.json:
        print_json({"id": added.id, "added": added.added})
    else:
        print(added.id)
    return 0


CAPTURE_SOURCE = "capture"


def _from_capture(store: Store, name: str, arguments: argparse.Namespace) -> tuple[str, datetime.datetime]:
    """Where and when the words of an entry the filing adds were written: the capture of the inbox
    they stand in, as it was created. The filing reads every capture, a worklog note too, so code
    checks what it may rest on: a capture in the inbox, no worklog note, its words in it."""
    if arguments.source is not None or arguments.at is not None or arguments.confirmed:
        raise UsageError(
            "--capture gives the source and the time, and stands on a quote: no --source, --at or --confirmed with it"
        )
    if arguments.quote is None:
        raise UsageError("an entry from a capture stands on --quote, the words as the capture holds them")
    # As the tool holds a session's words: a quote of a word or two stands in almost any capture.
    problem = form_problem(arguments.text, arguments.quote)
    if problem is not None:
        raise UsageError(problem)
    if PurePath(name).name != name or not name.endswith(".md"):
        raise UsageError(f"--capture names a capture of the inbox by its file name, not {name!r}")
    relative = f"{INBOX}/{name}"
    try:
        note = Note.parse(store.read_text(relative))
    except FileNotFoundError as error:
        raise UsageError(f"no capture {name} in the inbox") from error
    except (StoreError, UnicodeDecodeError, NoteFormatError) as error:
        raise ProblemError(f"{relative} cannot be read: {error}") from error
    fields = note.frontmatter
    if fields is None:
        raise UsageError(f"{relative} has no frontmatter; it is no capture")
    if fields.get(KIND) == KIND_WORKLOG:
        raise UsageError("a worklog note gives no entry: a program wrote it, the owner said none of it")
    if _is_a_kept_commitment(store, fields.get(FROM_PROPOSAL)):
        raise UsageError(
            "a capture of a kept commitment gives no entry: harvest put on the radar the commitments that"
            " name another side, and this one names nobody; file it as without the radar"
        )
    if entries.normalized(arguments.quote) not in entries.normalized(note.body):
        raise UsageError(f"the quote does not stand in {name}; copy the words as the capture holds them")
    created = read_created(fields)
    if created is None or not created.has_offset:
        raise UsageError(f"{relative} has no created time with its offset; run m2b ingest normalize first")
    return CAPTURE_SOURCE, created.value


def _is_a_kept_commitment(store: Store, proposal: str | None) -> bool:
    """Whether a capture's ``from_proposal`` names a kept commitment. Harvest files a kept commitment
    that names another side on the radar itself and writes one that names nobody as a capture, the
    owner's own plan as often as a promise: filed again it would be a promise to "someone" after all.
    A kept agreement or fact is no such capture, and its who-owes-whom the filing may put on the radar."""
    if not proposal:
        return False
    try:
        kept = proposals.load(store).entries.get(proposal)
    except (StoreError, ConfigError, ProposalsError) as error:
        raise ProblemError(f"{proposals.PROPOSALS_FILE} cannot be read: {error}") from error
    return kept is not None and kept.kind == COMMITMENT


def radar_close(arguments: argparse.Namespace, context: Context) -> int:
    _refuse_in_a_sweep_run(context, "closing an entry with a command")
    _refuse_inside_claude_code(context, "closing an entry")
    if (arguments.evidence is None) != (arguments.evidence_at is None):
        raise UsageError("--evidence and --evidence-at come together")
    store = _store(context)
    require_store_writable(store)
    evidence_at = _time(arguments.evidence_at, "--evidence-at") if arguments.evidence_at is not None else None
    radar = Radar(store)
    try:
        radar.close(arguments.id, arguments.outcome, arguments.evidence, evidence_at)
    except ValueError as error:
        raise UsageError(str(error)) from error
    tasks = _tasks(context)
    if tasks is not None:
        task_link.complete(tasks, radar.get(arguments.id))
    return 0


def radar_reopen(arguments: argparse.Namespace, context: Context) -> int:
    _refuse_in_a_sweep_run(context, "reopening an entry")
    store = _store(context)
    require_store_writable(store)
    radar = Radar(store)
    radar.reopen(arguments.id)
    tasks = _tasks(context)
    if tasks is not None:
        task_link.reopen(store, tasks, radar.get(arguments.id))
    return 0


def radar_edit(arguments: argparse.Namespace, context: Context) -> int:
    _refuse_in_a_sweep_run(context, "editing an entry")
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
    radar = Radar(store)
    try:
        radar.edit(arguments.id, **changes)
    except ValueError as error:
        raise UsageError(str(error)) from error
    tasks = _tasks(context)
    if "due" in changes and tasks is not None:
        entry = radar.get(arguments.id)
        task_link.redate(store, tasks, entry, entry.due)
    return 0


def radar_pending(arguments: argparse.Namespace, context: Context) -> int:
    """The items a sweep could not file, or the owner's answer to one: ``keep`` files it as a confirmed
    entry, ``drop`` removes it. An answer is the owner's own: refused in a sweep run and in a
    session's shell."""
    store = _store(context)
    if arguments.answer is None:
        if arguments.id is not None:
            raise UsageError("m2b radar pending keep <id> or drop <id>")
        found = _pending_items(store)
        if arguments.json:
            print_json([item.as_json() for item in found])
        else:
            for item in found:
                print(_pending_line(item))
        return 0
    if arguments.id is None:
        raise UsageError(f"m2b radar pending {arguments.answer} <id>: name the item")
    _refuse_in_a_sweep_run(context, f"{arguments.answer} of a pending item")
    _refuse_inside_claude_code(context, f"{arguments.answer} of a pending item")
    require_store_writable(store)
    now = datetime.datetime.now().astimezone().replace(microsecond=0)
    waiting = pending.Pending(store)
    try:
        if arguments.answer == "keep":
            print(f"kept {waiting.keep(arguments.id, now)}")
        else:
            waiting.drop(arguments.id, now)
            print(f"dropped {arguments.id}")
    except pending.PendingError as error:
        raise UsageError(str(error)) from error
    except (ValueError, RadarError) as error:
        raise ProblemError(f"pending item {arguments.id} could not be kept: {error}") from error
    return 0


def _pending_items(store: Store) -> list[pending.Item]:
    try:
        return pending.Pending(store).items()
    except pending.PendingError as error:
        raise ProblemError(str(error)) from error


def _pending_line(item: pending.Item) -> str:
    where = f"{item.source}, {iso(item.at)}"
    if item.words is None:
        return f"{item.id}  a message in {where}: {item.why}"
    return f'{item.id}  {item.kind} {item.who}: {item.text} ({where}): "{item.words}"; {item.why}'


def radar_held(arguments: argparse.Namespace, context: Context) -> int:
    when = _time(arguments.at, "--at") if arguments.at is not None else datetime.datetime.now().astimezone()
    store = _store(context)
    require_store_writable(store)
    try:
        Radar(store).held(arguments.id, when)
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


def _time_or_now(text: str, option: str) -> datetime.datetime:
    """A time with its offset, or ``now``: a skill that reads a source to its end has no clock of its
    own, and a source read today was read until the moment of the reading."""
    if text == NOW:
        return datetime.datetime.now().astimezone().replace(microsecond=0)
    return _time(text, option)


def _day(text: str | None, option: str) -> datetime.date | None:
    return parse_day(text, option) if text is not None else None


def _topic(store: Store, name: str | None) -> str | None:
    """The topic as the distillate names it; one the distillate lacks is refused, so an entry never
    waits under a topic no session is ever given."""
    if name is None:
        return None
    text = _distillate(store)
    wanted = name.strip().casefold()
    for block in split_topics(text).blocks:
        if block.topic.name.casefold() == wanted:
            return block.topic.name
    raise UsageError(f"the distillate has no topic {name!r}; an entry names a topic as its heading does, or none")
