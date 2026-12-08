"""The curation run, ``m2b curate``: preflight, the steps in their order, the review, the run record.

Only the machine ``store.json`` names curates, because iCloud gives no reliable lock shared between
machines; any other one refuses into its local log and never writes the run record. One run per
machine, held by the lock; the lock goes to every child, so a killed runner cannot leave a model
step editing ``memory/`` while a new run starts.

Preflight downloads what the run will read or write, checks the tasks backend and writes the run
record with ``state: running``; when any of that fails, the run stops with nothing else written,
records the cause (in the run record, or in the local log when even that cannot be written), and
the backoff makes the next attempt wait. After preflight every step runs whatever the one before
did (B13): a failing step is recorded and reported in the review, and when it is a core step the
run counts as failed, so the last successful run does not move; an add-on's failing step leaves the
run succeeded, so an add-on never holds back the core, and so do the reading of the sessions
(``glean_step``), which is in the run only while ``curation.read_sessions`` is on, and the last
step before the review, which lets proposals without an answer expire and brings the task for
those that wait up to date (``proposals_task``). The one
exception is a migration (``migrations``): the due ones run first, and when one fails the run goes
straight to the review, because every later step follows rules the store does not hold yet. Ingest
is skipped when the inbox holds nothing, refresh when no fact is past its day.

``refresh_all`` is the one-time backfill for lines written before ingest dated them: the run starts
whether due or not, and the refresh step also gets the fact files without ``until`` and the current
items without ``since``, one model step per batch (B43).

``sort_facts`` is the one-time sorting of a distillate written before topics existed: the run
starts whether due or not, and after refresh a fenced step moves facts lines into topics and writes
their headings. It may edit ``MEMORY.md`` alone; code compares afterwards and puts the file back when
more than headings and order changed (B51).

Ingest, refresh and lint are checked the same way, each against a snapshot of ``memory/`` taken
just before its model step (``memory_guard``): refresh is held to its due facts, ingest and lint
have their removed and rewritten facts lines listed in the review, and a line holding characters
that hide text undoes any of them. A runner stopped by SIGTERM still checks; a run that never
finished is checked by the next one, against the copy of ``memory/`` it saved.

A run in a store that is a git repository ends with one commit of what changed while it ran
(``run_commit``). The commit comes after the review and the finished record, so both are in it; the
record therefore names it only when it failed, and then the review is written once more to say so.
A failed commit never fails the run. A run stopped at preflight, or stopped before its end, is not
committed: what it changed stays in the work tree.

Before its first step such a run commits the captures in the inbox that git does not know, so that
reverting the run's commit puts them back into the inbox instead of deleting them. That commit
comes after preflight, which downloads the inbox, and it stays when the run is stopped later: it
holds the captures as they waited and nothing a step did. When it fails, it is the failed step
``commit`` from then on, so the review and the record the run's commit holds say so; when the
run's own commit is not made either, that one is named alone, because without it there is nothing
to revert.
"""

from __future__ import annotations

import contextlib
import dataclasses
import datetime
import functools
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path, PurePosixPath

from m2b import (
    current_check,
    current_topics,
    expiry,
    ingest,
    kept_edits,
    launcher,
    lesson_check,
    lint,
    proposal_answers,
    proposals,
    proposals_task,
    session_remotes,
)
from m2b.addons import CURATION_SLOTS, Addon, names_on, steps_in
from m2b.candidates import PREFIX_KEY
from m2b.config.errors import ConfigError, NotSetUpError
from m2b.config.machine import MachineConfig, load_machine_config
from m2b.config.profile import PROFILE_FILE_NAME, require_profile
from m2b.config.store_settings import (
    STORE_SETTINGS_FILE_NAME,
    StoreSettings,
    load_store_settings,
    write_store_format,
)
from m2b.curate import (
    glean_step,
    handed_in_intake,
    machine_state,
    memory_guard,
    migrations,
    model,
    report,
    run_commit,
)
from m2b.curate.due import PAUSED_MESSAGE, check_due
from m2b.harvest import HarvestReport, harvest
from m2b.journal import write_journal
from m2b.locale import Locale, load_locale
from m2b.notes.characters import with_hidden_written_out, without_hidden
from m2b.notes.layout import (
    CORPUS,
    HANDED_IN,
    INBOX,
    MEMORY,
    MEMORY_INDEX,
    STATE,
    STORE_CONTRACT,
    TASKS,
    journal_name,
    waiting_on_evicted,
)
from m2b.paths import MachinePaths
from m2b.review import StepFailure, reaches_the_owner, review_is_open, update_review
from m2b.run_record import (
    FAILED,
    RUN_RECORD,
    RUNNING,
    SKIPPED,
    SUCCEEDED,
    RunRecord,
    RunRecordError,
    StepResult,
    load_run_record,
    write_run_record,
)
from m2b.setup import write_store_contract
from m2b.sort_facts import sorting_problem
from m2b.store.base import DEFAULT_FETCH_TIMEOUT_SECONDS, FetchError, Scan, Store, StoreError, fetch_command
from m2b.store.factory import open_store
from m2b.tasks.base import Tasks, TasksError
from m2b.tasks.factory import open_tasks

__all__ = ["NotSetUpError", "RunOutcome", "RunRecordWriteError", "StoreError", "curate"]

PREFLIGHT = "preflight"
HARVEST = "harvest"
GLEAN = "glean"
INGEST = "ingest"
REFRESH = "refresh"
SORT = "sort"
LINT = "lint"
JOURNAL = "journal"
PROPOSALS = "proposals"
REVIEW = "review"
COMMIT = "commit"
# A failure between preflight and review that belongs to no step.
RUN = "run"

INGEST_SKILL = "m2b:ingest"
LINT_SKILL = "m2b:lint"
REFRESH_SKILL = "m2b:refresh"
SORT_SKILL = "m2b:sort-facts"
# The sorting step reads the fact files to judge a line and edits the distillate alone; ``m2b refresh
# due`` is read-only and tells the skill the store's folder and that it runs inside a curation run.
SORT_RULES = (
    "Bash(m2b refresh due *)",
    "Bash(m2b curate report *)",
    f"Read(<store>/{MEMORY}/**)",
    f"Edit(<store>/{MEMORY}/{MEMORY_INDEX})",
)
# The refresh step reads the archive for evidence and edits only the distillate and the fact files
# that are due; ``refresh_rules`` adds those files.
REFRESH_RULES = (
    "Bash(m2b refresh *)",
    "Bash(m2b curate report *)",
    f"Read(<store>/{MEMORY}/{MEMORY_INDEX})",
    f"Edit(<store>/{MEMORY}/{MEMORY_INDEX})",
    f"Read(<store>/{CORPUS}/**)",
)
# A backfill batch also searches for the captures about a current item; ``refresh_rules`` adds the
# batch's fact files.
REFRESH_ALL_RULES = (REFRESH_RULES[0], "Bash(m2b search *)", *REFRESH_RULES[1:])
# Lines per backfill model step: each costs about four tool calls, well inside ``curation.max_turns``.
BACKFILL_BATCH = 10
INGEST_RULES = (
    "Bash(m2b ingest *)",
    "Bash(m2b search *)",
    "Bash(m2b curate report *)",
    "Read(<store>/inbox/**)",
    "Read(<store>/memory/**)",
    "Edit(<store>/memory/**)",
)
# Where the curating machine offers the radar (`radar.add`), ingest adds from a capture, and from
# nothing else: the command checks that the words stand in that capture and that it is no worklog.
INGEST_RADAR_RULE = "Bash(m2b radar add --capture *)"
LINT_RULES = (
    "Bash(m2b lint *)",
    "Bash(m2b search *)",
    "Bash(m2b curate report *)",
    "Read(<store>/memory/**)",
    "Edit(<store>/memory/**)",
)
MODEL_STEPS = 3
# The reading of the sessions asks up to three models: the check of the block again, the reading,
# the check of a new lesson's sources.
READING_MODEL_STEPS = 3
# Harvest, journal, the proposals task and review have no timeout of their own; they get this much
# in the deadline. The journal's fetch of evicted month files is counted with the preflight fetch.
CODE_STEPS_MARGIN = datetime.timedelta(minutes=10)

NOT_CURATING = "not-curating"
ALREADY_RUNNING = "already-running"
NOT_DUE = "not-due"
PAUSED = "paused"


class RunRecordWriteError(StoreError):
    """The run record could not be written; the local run log holds the cause."""


class StepError(Exception):
    """A step ended without doing its work; the text says why."""


@dataclass(frozen=True)
class Skipped:
    """What a step returns when it had nothing to do."""

    reason: str


@dataclass(frozen=True)
class RefreshScope:
    """What a refresh model step may change: these fact files and their lines, and the current
    items the backfill gave it, by their ``(since ...)`` alone."""

    files: Sequence[str]
    current: Sequence[str] = ()


@dataclass(frozen=True)
class InboxBefore:
    """The inbox as an ingest step found it: its files, and the captures already marked ``facts_filed``."""

    files: set[str] = field(default_factory=set)
    facts_filed: set[str] = field(default_factory=set)


@dataclass(frozen=True)
class RunOutcome:
    """``succeeded`` or ``failed`` for a run that happened, else why none did."""

    state: str
    message: str
    record: RunRecord | None = None
    # What a run that happened did to the inbox, as a second line for whoever started it by hand;
    # None when no run happened or the inbox could not be listed.
    summary: str | None = None


def now() -> datetime.datetime:
    return datetime.datetime.now().astimezone()


def clock_on(day: datetime.date) -> Callable[[], datetime.datetime]:
    """A clock that starts on ``day`` at the time of day it is and runs on from there, so a run's
    steps keep their order and their durations, past midnight too: a test lets days pass with it
    (``m2b curate --today``). What measures a file's age against its own time keeps ``now``."""
    start = now()
    shift = datetime.datetime.combine(day, start.timetz()) - start
    return lambda: now() + shift


def curate(
    machine: MachinePaths,
    environ: Mapping[str, str],
    force: bool = False,
    clock: Callable[[], datetime.datetime] = now,
    fetch_timeout_seconds: float = DEFAULT_FETCH_TIMEOUT_SECONDS,
    refresh_all: bool = False,
    sort_facts: bool = False,
) -> RunOutcome:
    """Runs curation once when this machine curates, no run holds the lock and one is due (or forced,
    which ``refresh_all`` and ``sort_facts`` imply).

    A paused machine (``curation.paused``) runs only when forced; asked otherwise, as a schedule
    does, it reads nothing of the store and records the attempt, so the schedule shows it got here.
    """
    config = load_machine_config(machine)
    asked_by_hand = force or refresh_all or sort_facts
    if config.curation.paused and not asked_by_hand:
        machine_state.record_attempt(machine, machine_state.PAUSED, PAUSED_MESSAGE, clock())
        return RunOutcome(PAUSED, PAUSED_MESSAGE)
    store = open_store(config.store, machine.temp_dir)
    try:
        store.fetch([STORE_SETTINGS_FILE_NAME], fetch_timeout_seconds)
        settings = load_store_settings(store, for_writing=True)
    except (StoreError, ConfigError) as error:
        message = f"the curation run could not read {STORE_SETTINGS_FILE_NAME}: {error}"
        machine_state.log_event(machine, machine_state.UNRECORDED, message, clock())
        raise
    if settings.curating_machine != config.machine_id:
        message = (
            f"this machine ({config.machine_id}) is not the curating machine; {settings.curating_machine} is. "
            "m2b curate take-over moves curation here."
        )
        machine_state.log_event(machine, machine_state.REFUSED, message, clock())
        return RunOutcome(NOT_CURATING, message)
    if machine_state.lock_is_held(machine):
        return RunOutcome(ALREADY_RUNNING, "a curation run is already running on this machine")
    if not asked_by_hand:
        due = check_due(store, machine, clock())
        if not due.due:
            machine_state.record_attempt(machine, machine_state.NOT_DUE, due.reason, clock())
            return RunOutcome(NOT_DUE, f"no curation run is due: {due.reason}")
    lock = machine_state.RunLock(machine)
    if not lock.acquire():
        return RunOutcome(ALREADY_RUNNING, "a curation run is already running on this machine")
    try:
        return _Run(
            config, settings, store, machine, environ, lock, clock, fetch_timeout_seconds, refresh_all, sort_facts
        ).run()
    finally:
        lock.release()


@dataclass
class _Run:
    config: MachineConfig
    settings: StoreSettings
    store: Store
    machine: MachinePaths
    environ: Mapping[str, str]
    lock: machine_state.RunLock
    clock: Callable[[], datetime.datetime]
    fetch_timeout_seconds: float
    refresh_all: bool = False
    sort_facts: bool = False
    undated: expiry.Undated | None = None
    steps: list[StepResult] = field(default_factory=list)
    failures: list[StepFailure] = field(default_factory=list)
    # The steps whose failure goes into the review but leaves the run succeeded: the add-ons', the
    # reading of the sessions and the task for the proposals that wait.
    forgiven_steps: set[str] = field(default_factory=set)
    findings: list[report.Finding] = field(default_factory=list)
    last_success: datetime.datetime | None = None
    started: datetime.datetime | None = None
    # The copy of ``memory/`` from before this run's first migration or model step, once it is saved.
    memory_copy: Path | None = None
    # Changed facts lines: those of earlier runs the owner has not seen yet, and this run's.
    carried_changes: list[report.Finding] = field(default_factory=list)
    fact_changes: list[report.Finding] = field(default_factory=list)
    # Where the run is committed, and the store's listing from before its first write; without a
    # repository there is neither, and with one the listing is missing only when it failed.
    repository: run_commit.Repository | None = None
    listed_before: run_commit.StoreListing | None = None
    not_listed: str = ""
    # The notes the archive gained during the ingest step; None when the archive could not be listed.
    filed: int | None = 0

    def run(self) -> RunOutcome:
        started = self.clock()
        self._list_before_the_run()
        try:
            tasks, locale = self._preflight(started)
        # Whatever stops preflight is recorded, then raised again for the exit code.
        except Exception as error:
            self._stop_at_preflight(started, error)
            raise
        self._commit_waiting_captures(started)
        self.carried_changes = self._carried_changes(tasks)
        self._check_interrupted()
        self.started = started
        findings = self._run_steps(tasks, locale)
        self._keep_changes()
        self._step(REVIEW, lambda: update_review(tasks, findings, self.failures, started, locale), reported=False)
        record = self._finish(started, findings)
        problem = self._commit(started)
        if problem is not None:
            record = self._tell_of_failed_commit(
                problem, record, lambda: update_review(tasks, findings, self.failures, started, locale)
            )
        return _outcome(record, self._summary(record, findings))

    def _summary(self, record: RunRecord, findings: Sequence[report.Finding]) -> str | None:
        """The line after how the run ended: the captures it filed and what waits in the inbox,
        counted as ``m2b status`` counts it; None when either could not be counted.

        A run that ended well and still left something for the owner names the review task here;
        a failed step is named with the review in the first line already.
        """
        try:
            inbox = self.store.scan(INBOX)
        except StoreError:
            return None
        if self.filed is None:
            return None
        waiting = len(inbox.files) + len(inbox.evicted)
        line = f"inbox: {self.filed} {'capture' if self.filed == 1 else 'captures'} filed, {waiting} waiting"
        if record.state == SUCCEEDED and not record.message and (reaches_the_owner(findings) or self.failures):
            line += "; the review task in your list says what to look at"
        return line

    def _list_before_the_run(self) -> None:
        """Finds the repository a run is committed into and lists the store as the run found it."""
        if not self.config.curation.git_commit:
            return
        try:
            self.repository = run_commit.find_repository(
                self.store, self.environ, self.lock.pass_fds, named_directory=self.config.curation.git_directory
            )
            if self.repository is not None:
                self.listed_before = run_commit.listing(self.store)
        except (OSError, StoreError) as error:
            self.not_listed = f"the store could not be listed before the run: {error}"

    def _commit_waiting_captures(self, started: datetime.datetime) -> None:
        """Commits the captures git does not know, before a step files them.

        A failure is a failed step from here on, one that leaves the run succeeded: the review and
        the finished record are written with it, so the run's commit holds both as they are.
        """
        if self.repository is None or self.listed_before is None:
            return
        text = run_commit.captures_message(started)
        try:
            run_commit.commit_waiting_captures(self.repository, self.listed_before, text, self.machine.temp_dir)
            return
        except run_commit.StaleIndexError as error:
            problem = str(error)
        except (run_commit.CommitError, OSError, StoreError) as error:
            reason = str(error) or type(error).__name__
            problem = (
                "the captures in the inbox and what sessions handed in were not committed before the run, so "
                f"reverting the run's commit removes what it filed or took in instead of putting it back: {reason}"
            )
        self.forgiven_steps.add(COMMIT)
        self.steps.append(StepResult(COMMIT, FAILED, problem))
        self.failures.append(StepFailure(COMMIT, problem))

    def _commit(self, started: datetime.datetime) -> str | None:
        """Why the run is not committed although the store is a git repository; None when it is, or
        when there was nothing to commit or nothing to commit into."""
        if self.not_listed:
            return self.not_listed
        if self.repository is None or self.listed_before is None:
            return None
        # The message names the run's steps; a commit of the captures that failed is none of them.
        text = run_commit.message(started, [step for step in self.steps if step.name != COMMIT])
        try:
            renamed = ingest.carried_on(self.store)
            run_commit.commit(self.repository, self.listed_before, text, self.machine.temp_dir, (RUN_RECORD,), renamed)
        except run_commit.StaleIndexError as error:
            # The commit is made, so a failed commit of the captures still says what a revert does.
            return str(error)
        except (run_commit.CommitError, OSError, StoreError) as error:
            self._forget_failed_commit_of_the_captures()
            return str(error) or type(error).__name__
        return None

    def _forget_failed_commit_of_the_captures(self) -> None:
        """Without a commit of the run there is nothing to revert, so its failure is named alone."""
        self.steps = [step for step in self.steps if step.name != COMMIT]
        self.failures = [failure for failure in self.failures if failure.step != COMMIT]

    def _tell_of_failed_commit(self, problem: str, record: RunRecord, review: Callable[[], object]) -> RunRecord:
        """Puts a commit of the run that failed into the review and the record, which were written before it."""
        self.steps.append(StepResult(COMMIT, FAILED, problem))
        self.failures.append(StepFailure(COMMIT, problem))
        # A task list that fails here failed the review step too, or the record still says it.
        with contextlib.suppress(Exception):
            review()
        told = dataclasses.replace(record, steps=tuple(self.steps), message=self._failed_steps())
        try:
            self._write(told)
        except RunRecordWriteError as error:
            machine_state.log_event(
                self.machine, machine_state.UNRECORDED, f"{error}; {COMMIT}: {problem}", self.clock()
            )
        return told

    def _preflight(self, started: datetime.datetime) -> tuple[Tasks, Locale]:
        # Against the files' own times: how old a leftover is, on the wall clock, not the run's day.
        machine_state.clear_leftovers(self.machine, now())
        self.last_success = self._previous_success()
        paths = _preflight_paths(started)
        try:
            self.store.fetch(paths, self.fetch_timeout_seconds)
        except FetchError:
            # A capture that will not download waits in the inbox: ingest leaves it for the next run
            # and names it. A proposal a session handed in waits in its folder the same way.
            # Anything else the run reads or writes must be here.
            missing = self.store.check_local([path for path in paths if path != INBOX])
            if any(not _waits_where_it_is(path) for path in missing):
                raise
        if self.last_success is None:
            self.last_success = self._previous_success()
        locale = load_locale(require_profile(self.store).language)
        tasks = open_tasks(self.settings.tasks, self.store, self.config.executables)
        tasks.check_reachable()
        if self.refresh_all:
            # Read here so the deadline counts the batches; the refresh step reads again if this fails.
            with contextlib.suppress(StoreError):
                self.undated = expiry.undated(self.store)
        self._write(self._record(RUNNING, started, deadline_at=started + self._step_timeouts()))
        return tasks, locale

    def _check_interrupted(self) -> None:
        """Compares what a run that never stored its changes left in ``memory/`` with its copy.

        A run stopped hard (SIGKILL, a machine that lost power, a second signal during its check)
        never compared ``memory/`` after its step; this run does: a line that hides text and every
        facts line removed or rewritten go to the review. The copy stays marked until this run
        stores the findings that name it, so a run stopped in between, at preflight or later,
        leaves the check to the next one, which compares the oldest marked copy and so loses
        nothing. ``memory/`` is not put back, since the owner may have edited it since.
        """
        # On this machine any run past preflight clears the marks, so a copy from before the last
        # successful run means another machine curated since; its edits are no interruption.
        copies = [
            copy
            for copy in machine_state.unchecked_copies(self.machine)
            if self.last_success is None or (_copy_started(copy) or self.last_success) >= self.last_success
        ]
        if copies:
            self.fact_changes += _interrupted_changes(copies[0], self.store)

    def _previous_success(self) -> datetime.datetime | None:
        try:
            previous = load_run_record(self.store)
        except (RunRecordError, StoreError):
            return None
        return previous.last_success if previous else None

    def _stop_at_preflight(self, started: datetime.datetime, error: Exception) -> None:
        self.steps = [StepResult(PREFLIGHT, FAILED, str(error))]
        message = f"{PREFLIGHT}: {error}"
        failed = self._record(FAILED, started, finished_at=self.clock(), message=message)
        self._close(failed, message)

    def _carried_changes(self, tasks: Tasks) -> list[report.Finding]:
        """Changed facts lines of earlier runs, while the review task that shows them is still open.

        A review task the owner completed or deleted means they have seen them. When the task list
        cannot say, the changes stay: losing them is worse than showing them once more.
        """
        try:
            if tasks.lists_every_task() and not review_is_open(tasks):
                return []
        except Exception:
            pass
        return machine_state.load_memory_changes(self.machine)

    def _keep_changes(self) -> None:
        """Stores the changed facts lines for the next run and removes the copies nothing names any more."""
        pending = self.carried_changes + self.fact_changes
        keep = {self.memory_copy} if self.memory_copy is not None else set()
        try:
            machine_state.save_memory_changes(self.machine, pending)
            machine_state.clear_unchecked(self.machine)
            copies = machine_state.memory_copies(self.machine)
            named = copies.iterdir() if copies.is_dir() else iter(())
            keep |= {copy for copy in named if any(str(copy) in finding.text for finding in pending)}
            machine_state.prune_memory_copies(self.machine, keep)
        except OSError as error:
            self.failures.append(StepFailure(RUN, f"the changed facts lines could not be kept: {error}"))

    def _run_steps(self, tasks: Tasks, locale: Locale) -> list[report.Finding]:
        """The steps between preflight and review, with the findings they left.

        Preflight wrote a ``running`` record, so whatever fails here outside a step must still
        end in a finished record and the backoff; it becomes a failed step named ``run``.
        """
        token: str | None = None
        try:
            token = report.open_run(self.machine)
            self._steps(tasks, locale, token)
            return self._changes_first() + report.read_findings(self.machine, token)
        except Exception as error:
            text = str(error) or type(error).__name__
            self.steps.append(StepResult(RUN, FAILED, text))
            self.failures.append(StepFailure(RUN, text))
            return self._changes_first()
        finally:
            if token is not None:
                with contextlib.suppress(OSError):
                    report.close_run(self.machine, token)

    def _changes_first(self) -> list[report.Finding]:
        return [*self.carried_changes, *self.findings, *self.fact_changes]

    def _steps(self, tasks: Tasks, locale: Locale, token: str) -> None:
        for migration in migrations.due(self.settings.format):
            self._step(migrations.step_name(migration), functools.partial(self._migrate, migration))
            if self.steps[-1].result == FAILED:
                return
            # The undated lines preflight read for ``--refresh-all`` are from before the migration.
            self.undated = None
        self._step(HARVEST, lambda: self._harvest(tasks, locale))
        if self.config.curation.read_sessions:
            self.forgiven_steps.add(GLEAN)
            self._step(GLEAN, self._glean)
        self._addons("before_ingest", token)
        self._step(INGEST, lambda: self._ingest_counting_the_filed(token))
        self._addons("after_ingest", token)
        self._step(REFRESH, lambda: self._refresh(tasks, locale, token))
        if self.sort_facts:
            self._step(SORT, lambda: self._sort(token))
        self._step(LINT, lambda: self._lint(tasks, token))
        self._step(JOURNAL, lambda: self._journal(tasks))
        self._addons("after_journal", token)
        self.forgiven_steps.add(PROPOSALS)
        self._step(PROPOSALS, lambda: self._proposals_task(tasks, locale))

    def _step(self, name: str, action: Callable[[], object], reported: bool = True) -> None:
        """Runs one step; a failure is recorded, and reported in the review unless it is the review.

        An action that returns ``Skipped`` did not need to run.
        """
        try:
            result = action()
        # A failing step must not stop the run (B13); whatever it raised is its result.
        except Exception as error:
            text = str(error) or type(error).__name__
            self.steps.append(StepResult(name, FAILED, text))
            if reported:
                self.failures.append(StepFailure(name, text))
            return
        if isinstance(result, Skipped):
            self.steps.append(StepResult(name, SKIPPED, result.reason))
        else:
            self.steps.append(StepResult(name, SUCCEEDED))

    def _save_memory_copy(self, before: memory_guard.Snapshot) -> None:
        """Keeps ``memory/`` as it was before the run's first step that may change it, in machine state."""
        if self.memory_copy is None:
            copy = machine_state.memory_copy(self.machine, self.started or self.clock())
            before.save(copy)
            machine_state.mark_unchecked(self.machine, copy)
            self.memory_copy = copy

    def _update_store_contract(self, store_format: int) -> None:
        """Keeps the format number in ``STORE.md`` current, before ``format`` is written.

        Setup creates the file; a migration only rewrites one that exists. Nothing in a run reads
        it, so on iCloud it may be in the cloud only: then it is named in the review instead of
        fetched, because a file that will not download must not stop the migration.
        """
        if not self.store.exists(STORE_CONTRACT):
            return
        if self.store.is_evicted(STORE_CONTRACT):
            self.findings.append(
                report.Finding(
                    RUN,
                    report.ACTION,
                    f"{STORE_CONTRACT} is not downloaded, so it still names an older store format; "
                    "run /m2b:m2b setup once to write it again",
                )
            )
            return
        write_store_contract(self.store, dataclasses.replace(self.settings, format=store_format))

    def _migrate(self, migration: migrations.Migration) -> None:
        """One migration, checked in code; on any failure ``memory/`` goes back and ``format`` stays."""
        before = memory_guard.Snapshot.take(self.store)
        self._save_memory_copy(before)
        try:
            migration.apply(self.store)
            after = memory_guard.Snapshot.take(self.store)
            problem = memory_guard.unsafe_line(before, after) or migration.problem(before, after)
            if problem is None:
                self._update_store_contract(migration.target)
                self.settings = write_store_format(self.store, migration.target)
        except Exception as error:
            before.restore(self.store)
            raise StepError(f"{migration.summary}: {error}; memory/ is as it was before the step") from error
        if problem is not None:
            before.restore(self.store)
            raise StepError(f"{migration.summary}: {problem}; memory/ is as it was before the step")
        self._report_fact_changes(migrations.step_name(migration), before, after, InboxBefore())

    def _harvest(self, tasks: Tasks, locale: Locale) -> None:
        self._put_kept_edits_in_place()
        result = HarvestReport()
        try:
            harvest(
                self.store,
                tasks,
                locale.text(PREFIX_KEY),
                self.clock(),
                result,
                self.config.machine_id,
                radar=self.config.radar.add,
            )
        finally:
            # A harvest that fails has still said what waits and why.
            self.findings += [report.Finding(HARVEST, report.ACTION, problem) for problem in result.problems]
            self.findings += [
                report.Finding(
                    HARVEST, report.INFO, f"a fix you kept waits for {place}: the next session there applies it"
                )
                for place in result.fixes
            ]
            self.findings += [
                report.Finding(
                    HARVEST, report.INFO, f"the lesson {name} is removed: the lesson you kept takes its place"
                )
                for name in result.replaced
            ]
            self.findings += [
                report.Finding(HARVEST, report.INFO, f"the lesson {name} is removed: you dropped it")
                for name in result.lessons_dropped
            ]
        current_check.settle(self.store, tasks, self.clock().date(), task_list=self._task_list())
        removed = lesson_check.settle(self.store, tasks, self.clock().date(), task_list=self._task_list())
        self.findings += [
            report.Finding(HARVEST, report.INFO, f"the lesson {name} is removed: you said it no longer holds")
            for name in removed
        ]

    def _put_kept_edits_in_place(self) -> None:
        """The owner's kept edits become their fact files, before the ingest step's snapshot.

        ``memory/`` as it was before is saved first, so the copy the review names holds the fact
        file the edit replaced. Without that copy no edit is put in place: they wait.
        """
        try:
            if kept_edits.waiting(self.store):
                self._save_memory_copy(memory_guard.Snapshot.take(self.store))
            edits = kept_edits.put_in_place(self.store)
        except (OSError, StoreError) as error:
            self.findings.append(
                report.Finding(HARVEST, report.ACTION, f"the edits you kept wait for the next run: {error}")
            )
            return
        self.findings += [
            report.Finding(
                HARVEST,
                report.INFO,
                f"your edit of {placed.fact_file} is in place ({placed.capture}); "
                "the ingest step brings its line in the distillate in step",
            )
            for placed in edits.placed
        ]
        self.findings += [
            report.Finding(
                HARVEST,
                report.ACTION,
                f"{_edit_of(refused.fact_file)} was not put in place ({refused.capture}): {refused.reason}; "
                "it is in the archive",
            )
            for refused in edits.refused
        ]
        self.findings += [report.Finding(HARVEST, report.ACTION, text) for text in edits.waiting]

    def _take_in_handed_in(self) -> bool:
        """What sessions handed in becomes proposals that wait; whether there was anything to say of it.

        After the reading of the sessions: where a session handed in what a reading of the same
        run proposes too, the reading's proposal is the one that waits, worded from what the
        person typed and pasted alone. What stops the taking in stops no run: the files wait
        where they are, and the review says so.
        """
        try:
            intake = handed_in_intake.take_in(self.store, self.clock(), self._handed_in_a_revert_puts_back())
        except Exception as error:
            text = str(error) or type(error).__name__
            problem = f"what sessions handed in was not taken in ({text}); the next run takes it in"
            self.findings.append(report.Finding(PROPOSALS, report.ACTION, problem))
            return True
        self.findings += [report.Finding(PROPOSALS, report.INFO, note) for note in intake.notes]
        self.findings += [report.Finding(PROPOSALS, report.ACTION, problem) for problem in intake.problems]
        return bool(intake.notes or intake.problems)

    def _handed_in_a_revert_puts_back(self) -> frozenset[str] | None:
        """The handed-in files a run that commits may take in, or None for a run that makes no commit.

        Where git cannot say, none: the files wait for a run in which it can.
        """
        if self.repository is None or self.listed_before is None:
            return None
        try:
            return run_commit.handed_in_in_head(self.repository) & self.listed_before.files.keys()
        except (run_commit.CommitError, OSError, StoreError):
            return frozenset()

    def _glean(self) -> Skipped | None:
        """What the person typed since the last reading; the model only when a session has a prompt."""
        started = self.started or self.clock()
        # Before the reading, so a lesson a source states now is out of the block when a new one is weighed.
        rechecked = glean_step.recheck_lessons(self.store, self.config, self.machine, self.environ, self.lock.pass_fds)
        self.findings += [report.Finding(GLEAN, report.INFO, note) for note in rechecked]
        try:
            reading = glean_step.propose(
                self.store, self.config, self.machine, self.environ, started, self.lock.pass_fds
            )
        # Whatever stopped the reading, the review says what the step was for and that nothing is lost.
        except Exception as error:
            text = str(error) or type(error).__name__
            raise StepError(
                f"the sessions were not read for proposals ({text}); the next run reads them again"
            ) from error
        self.findings += [report.Finding(GLEAN, report.INFO, note) for note in reading.notes]
        return Skipped(reading.skipped) if reading.skipped is not None else None

    def _proposals_task(self, tasks: Tasks, locale: Locale) -> Skipped | None:
        """What sessions handed in, what time makes of the proposals, then the one task for those that wait.

        In every run, whether or not it reads the sessions: harvest settles answers in every run,
        a session hands in without a reading, and a proposal expires or is forgotten by the
        calendar, not by a reading.

        Only a task list that did not answer clears by itself, so only then the review says the next
        run does it; any other cause says itself what it takes.
        """
        not_done = "the task for the proposals that wait was not brought up to date"
        took_in = self._take_in_handed_in()
        try:
            aged = proposal_answers.expire(self.store, self.clock())
            if aged.expired:
                self.findings.append(report.Finding(PROPOSALS, report.INFO, _expired_note(aged.expired)))
            outcome = proposals_task.update(self.store, tasks, locale)
        except Exception as error:
            cause = str(error) or type(error).__name__
            if isinstance(error, TasksError):
                raise StepError(f"{not_done} ({cause}); the next run does it") from error
            raise StepError(f"{not_done}: {cause}") from error
        # A step that took something in, let a proposal expire or forgot one did run, also when no task changed for it.
        if outcome.had_nothing_to_do and not (took_in or aged.expired or aged.forgotten):
            return Skipped("no proposal waits for an answer")
        return None

    def _journal(self, tasks: Tasks) -> None:
        result = write_journal(
            self.store,
            tasks,
            self.settings.journal_since,
            self.clock(),
            fetch_timeout_seconds=self.fetch_timeout_seconds,
        )
        self.findings += [report.Finding(JOURNAL, report.ACTION, problem) for problem in result.problems]

    def _task_list(self) -> str:
        return current_check.task_list_of(self.settings.tasks.backend, self.settings.tasks.list_name)

    def _ingest_counting_the_filed(self, token: str) -> Skipped | None:
        """The ingest step, and how many captures it filed, also when it failed after filing some.

        Counted is what reached the archive, one note for a capture and the sidecar note for a
        bundle: what left the inbox would miss a capture the harvest step wrote in this run and
        count a file that normalize only renamed.
        """
        before = self._archive()
        try:
            return self._ingest(token)
        finally:
            after = self._archive()
            self.filed = None if before is None or after is None else _notes_gained(before, after)

    def _archive(self) -> Scan | None:
        try:
            return self.store.scan(CORPUS)
        except StoreError:
            return None

    def _ingest(self, token: str) -> Skipped | None:
        """The model only when something in the inbox can be filed: a file the last run could not file
        and that has not changed since is reported again, in code, and starts nothing."""
        inbox = self.store.scan(INBOX)
        # A capture that is not downloaded waits for a run that is due anyway: noted as it is now,
        # it makes no run due by itself (``due``), and no model step starts for it alone.
        machine_state.save_evicted_inbox(
            self.machine, {path: mtime for path in inbox.evicted if (mtime := self._mtime(path)) is not None}
        )
        if not inbox.files and not inbox.evicted:
            machine_state.save_stuck_inbox(self.machine, {})
            return Skipped("the inbox is empty")
        stuck = machine_state.load_stuck_inbox(self.machine)
        bundled = waiting_on_evicted(inbox.files, inbox.evicted)
        # An edit harvest could not put in place waits for it, named in the review; the model has
        # nothing to file from it.
        unplaced = set(kept_edits.waiting(self.store))
        local = [path for path in inbox.files if path not in bundled and path not in unplaced]
        if all(self._mtime(path) == stuck.get(path) for path in local):
            # The ingest skill names evicted captures itself when it runs; here no model step does.
            self._name_evicted(inbox.evicted)
            self.findings += [
                report.Finding(INGEST, report.ACTION, text) for text in ingest.pending(self.store).problems
            ]
            if not local:
                return Skipped("only captures that are not downloaded wait in the inbox")
            return Skipped("only files the last run could not file wait in the inbox")
        # Only a step that ran to its end had normalize try every file; a failed one leaves them due.
        rules = (*INGEST_RULES, INGEST_RADAR_RULE) if self.config.radar.add else INGEST_RULES
        self._guarded(INGEST, INGEST_SKILL, rules, token)
        self._record_stuck(set(inbox.files))
        return None

    def _name_evicted(self, evicted: Sequence[str]) -> None:
        if evicted:
            text = f"not downloaded, left for the next run: {', '.join(evicted)}"
            self.findings.append(report.Finding(INGEST, report.INFO, text))

    def _record_stuck(self, seen: set[str]) -> None:
        """Notes the inbox files ingest saw and left because it cannot file them, so they make no run due.

        A file that came in during the step was never offered to normalize, so it stays due.
        """
        try:
            left = [path for path in ingest.pending(self.store).stuck if path in seen]
            machine_state.save_stuck_inbox(self.machine, {path: mtime for path in left if (mtime := self._mtime(path))})
        except (OSError, StoreError):
            # Without the note the file makes the next run due again, as it did before.
            machine_state.save_stuck_inbox(self.machine, {})

    def _mtime(self, path: str) -> int | None:
        try:
            return self.store.path(path).stat().st_mtime_ns
        except OSError:
            return None

    def _refresh(self, tasks: Tasks, locale: Locale, token: str) -> Skipped | None:
        """The model only for facts past their day, and allowed to edit those files alone (B41); quiet
        current items and quiet lessons about a command become questions to the owner (B42, B283)."""
        found = expiry.due(self.store, self.clock().date())
        prefix = locale.text(current_check.PREFIX_KEY)
        current_check.ask(self.store, tasks, found.current, prefix, task_list=self._task_list())
        quiet_lessons = lesson_check.quiet(
            self.store, self.machine, self.clock().date(), corrections_counted=self.config.curation.read_sessions
        )
        lesson_prefix = locale.text(lesson_check.PREFIX_KEY)
        lesson_check.ask(self.store, tasks, quiet_lessons, lesson_prefix, task_list=self._task_list())
        if self.refresh_all:
            return self._backfill([fact.path for fact in found.facts], token)
        if not found.facts:
            return Skipped("no fact is past its day")
        due_files = [fact.path for fact in found.facts]
        self._guarded(REFRESH, REFRESH_SKILL, refresh_rules(due_files), token, scope=RefreshScope(due_files))
        return None

    def _backfill(self, due_files: list[str], token: str) -> Skipped | None:
        """One model step per batch of undated lines, each allowed the due fact files and its own; a
        file that could not be read is reported, since no later run lists undated lines."""
        undated = self.undated if self.undated is not None else expiry.undated(self.store)
        self.findings += [
            report.Finding(REFRESH, report.ACTION, text)
            for text in [
                *(
                    f"{path} is not downloaded, so the backfill left it undated: run {fetch_command(path)}, "
                    "then m2b curate --refresh-all again"
                    for path in undated.evicted
                ),
                *(
                    f"{item.path} could not be read ({item.reason}), so the backfill left it undated"
                    for item in undated.unreadable
                ),
            ]
        ]
        work = expiry.batches(undated, BACKFILL_BATCH) or ([expiry.Batch([], [])] if due_files else [])
        if not work:
            return Skipped("no fact is past its day and no line read is undated")
        errors: list[str] = []
        for number, batch in enumerate(work, start=1):
            environ = {**self.environ, model.REFRESH_ALL_VARIABLE: batch.to_json()}
            files = due_files + batch.facts
            rules = refresh_rules(files, REFRESH_ALL_RULES)
            try:
                self._guarded(REFRESH, REFRESH_SKILL, rules, token, environ, RefreshScope(files, batch.current))
            except (StepError, StoreError) as error:
                errors.append(f"batch {number} of {len(work)}: {error}")
        if errors:
            raise StepError("; ".join(errors))
        return None

    def _sort(self, token: str) -> Skipped | None:
        """The fenced sorting step, then the check that it only moved lines and wrote headings."""
        path = f"{MEMORY}/{MEMORY_INDEX}"
        try:
            before = self.store.read_bytes(path)
        except FileNotFoundError:
            return Skipped(f"there is no {path} to sort")
        self._save_memory_copy(memory_guard.Snapshot.take(self.store))
        try:
            self._model(SORT_SKILL, SORT_RULES, token)
        # A step that failed after a bad edit still puts the file back, and says so; one stopped
        # by SIGTERM puts it back and lets the exit go on, also when that check fails.
        except BaseException as error:
            if not isinstance(error, Exception):
                with contextlib.suppress(Exception):
                    self._sorting_problem(path, before)
                raise
            problem = self._sorting_problem(path, before)
            if problem is None:
                raise
            raise StepError(f"{error}; {problem}; {path} is as it was before") from error
        problem = self._sorting_problem(path, before)
        if problem is not None:
            raise StepError(f"{problem}; {path} is as it was before")
        return None

    def _sorting_problem(self, path: str, before: bytes) -> str | None:
        """Whatever went wrong in the step, a file changed beyond sorting goes back."""
        try:
            after = self.store.read_bytes(path)
        except FileNotFoundError:
            after = b""
        problem = memory_guard.unsafe_line(
            memory_guard.Snapshot({path: before}), memory_guard.Snapshot({path: after})
        ) or sorting_problem(before.decode("utf-8", errors="replace"), after.decode("utf-8", errors="replace"))
        if problem is not None:
            self.store.replace(path, before)
        return problem

    def _lint(self, tasks: Tasks, token: str) -> None:
        """The model only for what needs reading: a broken memory link with exactly one candidate.

        Otherwise the code does what the lint skill would: the safe fixes, then every finding left
        goes to the run's review. A model step costs money and time at every run, so the code takes
        everything it can decide. First, in code, a current item above the topics that names one
        topic moves under it, so the scan measures the distillate a session will get.
        """
        current_topics.place(self.store)
        scanned = lint.scan(self.store, tasks, self._remote_notes(), self.clock())
        if any(finding.code == lint.BROKEN_LINK and len(finding.candidates) == 1 for finding in scanned.findings):
            self._guarded(LINT, LINT_SKILL, LINT_RULES, token)
            return
        # The wall clock: a fix removes temporary files by their age (``clear_leftovers`` above).
        if lint.fix(self.store, tasks, now()):
            scanned = lint.scan(self.store, tasks, self._remote_notes(), self.clock())
        self.findings += [report.Finding(LINT, finding.kind, finding.text) for finding in scanned.findings]

    def _remote_notes(self) -> Path:
        """Where this machine notes the remotes of session folders: lint checks project topics by them."""
        return self.machine.state_dir / session_remotes.NOTES_FOLDER

    def _guarded(
        self,
        step: str,
        skill: str,
        rules: Sequence[str],
        token: str,
        environ: Mapping[str, str] | None = None,
        scope: RefreshScope | None = None,
    ) -> None:
        """A model step that may edit ``memory/``, compared with a snapshot afterwards, also when it failed.

        Without a snapshot there is nothing to compare with, so the model does not start.
        """
        before = memory_guard.Snapshot.take(self.store)
        inbox = self._inbox_before() if step == INGEST else InboxBefore()
        self._save_memory_copy(before)
        try:
            self._model(skill, rules, token, environ)
        # SIGTERM reaches here as ``SystemExit`` once the model is stopped: memory/ is checked and
        # put back before the runner goes, and the exit goes on.
        except BaseException as error:
            if not isinstance(error, Exception):
                # A check that fails must not keep the runner from stopping; the next run compares.
                with contextlib.suppress(Exception):
                    self._memory_problem(step, before, scope, inbox)
                raise
            problem = self._memory_problem(step, before, scope, inbox)
            if problem is None:
                raise
            raise StepError(f"{error}; {problem}") from error
        problem = self._memory_problem(step, before, scope, inbox)
        if problem is not None:
            raise StepError(problem)

    def _inbox_before(self) -> InboxBefore:
        files = set(self.store.scan(INBOX).files)
        flagged = {capture.file for capture in ingest.pending(self.store).captures if capture.facts_filed}
        return InboxBefore(files, flagged)

    def _memory_problem(
        self, step: str, before: memory_guard.Snapshot, scope: RefreshScope | None, inbox: InboxBefore
    ) -> str | None:
        """Why ``memory/`` went back to ``before``, or None when the step's edits stay (and are reported)."""
        after = memory_guard.Snapshot.take(self.store)
        problem = memory_guard.unsafe_line(before, after) or memory_guard.lessons_changed(before, after)
        if problem is None and scope is not None:
            problem = memory_guard.refresh_problem(before, after, scope.files, scope.current)
        if problem is not None:
            before.restore(self.store)
            # The captures are in the archive by now; what they said is found there, not in memory/.
            filed = self._filed(inbox)
            # A placed edit stays in its fact file, which was in place before the step; filed again,
            # its line in the distillate follows.
            edits = kept_edits.back_to_inbox(self.store, filed)
            filed = [name for name in filed if name not in edits]
            archived = f"; the captures it filed are in the archive: {', '.join(filed)}" if filed else ""
            archived += f"; the edits it filed are back in the inbox: {', '.join(edits)}" if edits else ""
            # A capture still waiting must not tell the next run its facts are in memory/.
            unflagged = self._unflag(inbox)
            cleared = (
                f"; facts_filed was taken off {', '.join(unflagged)}, so the next run files their facts"
                if unflagged
                else ""
            )
            return f"{problem}; memory/ is as it was before the step{archived}{cleared}"
        if scope is None:
            self._report_fact_changes(step, before, after, inbox)
        return None

    def _filed(self, inbox: InboxBefore) -> list[str]:
        """The captures that left the inbox during the step, by name."""
        return sorted(PurePosixPath(path).name for path in inbox.files - set(self.store.scan(INBOX).files))

    def _unflag(self, inbox: InboxBefore) -> list[str]:
        """Takes ``facts_filed`` off the captures that gained it during the step; their names."""
        if not inbox.files:
            return []
        gained = [
            capture.file
            for capture in ingest.pending(self.store).captures
            if capture.facts_filed and capture.file not in inbox.facts_filed
        ]
        for name in gained:
            ingest.clear_facts_filed(self.store, name)
        return gained

    def _report_fact_changes(
        self, step: str, before: memory_guard.Snapshot, after: memory_guard.Snapshot, inbox: InboxBefore
    ) -> None:
        changes = memory_guard.fact_change_list(before, after)
        if not changes:
            return
        self.fact_changes += [
            report.Finding(step, report.ACTION, change.described(), change.as_json()) for change in changes
        ]
        filed = self._filed(inbox)
        captures = f"; captures filed in this step: {', '.join(filed)}" if filed else ""
        saved = self.memory_copy
        # The path comes first: the review cuts a finding at ``report.MAX_TEXT_CHARACTERS``, and a
        # long list of captures may lose its end, not the path the owner needs.
        self.fact_changes.append(
            report.Finding(
                step,
                report.ACTION,
                f"memory/ as it was before this run is in {saved}; check the changes above{captures}",
                {"kind": memory_guard.COPY, "path": str(saved), "captures": filed},
            )
        )

    def _model(self, skill: str, rules: Sequence[str], token: str, environ: Mapping[str, str] | None = None) -> None:
        plugin_dirs = {launcher.CORE_PLUGIN: launcher.PLUGIN_ROOT}
        # The step's commands count from the run's day, not their own clock (``m2b curate --today``).
        step_environ = {**(environ or self.environ), model.TODAY_VARIABLE: self.clock().date().isoformat()}
        run = model.model_step(
            self.config, self.machine, step_environ, skill, rules, token, plugin_dirs, self.lock.pass_fds
        )
        if run.error:
            raise StepError(run.error)
        if run.denials:
            raise StepError(f"denied {len(run.denials)} tool call(s) outside its rules")

    def _addons(self, slot: str, token: str) -> None:
        for addon in steps_in(slot, self.config.addons):
            self.forgiven_steps.add(addon.name)
            self._step(addon.name, functools.partial(self._addon, addon, token))

    def _addon(self, addon: Addon, token: str) -> None:
        """An add-on's step, run from this plugin's folder while the add-on is on; an add-on that
        is off runs nothing."""
        assert addon.step is not None
        command = [str(launcher.PLUGIN_ROOT / addon.step.command[0]), *addon.step.command[1:]]
        environ = {**self.environ, model.CURATION_RUN_VARIABLE: "1", report.RUN_TOKEN_VARIABLE: token}
        timeout = self.config.curation.model_timeout_minutes * 60
        with model.empty_folder(self.machine.temp_dir) as work:
            end = model.run_supervised(command, work, environ, timeout, pass_fds=self.lock.pass_fds)
        if end.timed_out:
            raise StepError(f"timed out after {self.config.curation.model_timeout_minutes} minutes")
        if end.returncode != 0:
            raise StepError(end.failure())

    def _finish(self, started: datetime.datetime, findings: list[report.Finding]) -> RunRecord:
        """The finished record, written. A failed core step fails the run (B13, B63); a failed add-on
        step, a failed reading of the sessions and a task for the waiting proposals that could not
        be brought up to date only reach the review.

        Such a failure that does not clear by itself must not hold back the filing of the inbox
        with the backoff, nor keep the run due at every session start.
        """
        failed = [step for step in self.steps if step.result == FAILED]
        message = self._failed_steps()
        state = FAILED if any(step.name not in self.forgiven_steps for step in failed) else SUCCEEDED
        record = self._record(state, started, finished_at=self.clock(), message=message, findings=tuple(findings))
        self._close(record, message or "the run succeeded")
        return record

    def _failed_steps(self) -> str:
        """The failed steps with their reasons, as the record's message names them."""
        return "; ".join(f"{step.name}: {step.detail}" for step in self.steps if step.result == FAILED)

    def _close(self, record: RunRecord, message: str) -> None:
        """Writes the finished record, moves the backoff and logs the outcome once."""
        now = self.clock()
        if record.state == SUCCEEDED:
            machine_state.reset_backoff(self.machine)
        else:
            machine_state.record_failure(self.machine, now)
        try:
            self._write(record)
        except RunRecordWriteError as error:
            machine_state.log_event(
                self.machine, machine_state.UNRECORDED, f"{error}; the run {record.state}: {message}", now
            )
            return
        kind = machine_state.SUCCEEDED if record.state == SUCCEEDED else machine_state.FAILED
        machine_state.log_event(self.machine, kind, message, now)

    def _record(
        self,
        state: str,
        started: datetime.datetime,
        finished_at: datetime.datetime | None = None,
        message: str = "",
        deadline_at: datetime.datetime | None = None,
        findings: tuple[report.Finding, ...] = (),
    ) -> RunRecord:
        return RunRecord(
            state=state,
            machine_id=self.config.machine_id,
            started_at=started,
            finished_at=finished_at,
            message=message,
            deadline_at=deadline_at,
            last_succeeded_at=self.last_success,
            steps=tuple(self.steps),
            findings=findings,
            addons=names_on(self.config.addons),
        )

    def _write(self, record: RunRecord) -> None:
        try:
            write_run_record(self.store, record)
        except (OSError, StoreError) as error:
            raise RunRecordWriteError(f"the run record {RUN_RECORD} could not be written: {error}") from error

    def _step_timeouts(self) -> datetime.timedelta:
        """An upper bound on the run from its start: past it, a ``running`` record is an interrupted run."""
        addon_steps = sum(len(steps_in(slot, self.config.addons)) for slot in CURATION_SLOTS)
        step = datetime.timedelta(
            minutes=self.config.curation.model_timeout_minutes, seconds=model.DEFAULT_GRACE_SECONDS
        )
        # Preflight fetches once, the journal once more for older month files.
        fetch = 2 * datetime.timedelta(seconds=self.fetch_timeout_seconds)
        backfill = len(expiry.batches(self.undated, BACKFILL_BATCH)) - 1 if self.undated is not None else 0
        optional = (1 if self.sort_facts else 0) + (READING_MODEL_STEPS if self.config.curation.read_sessions else 0)
        model_steps = MODEL_STEPS + max(backfill, 0) + addon_steps + optional
        return fetch + step * model_steps + CODE_STEPS_MARGIN


def refresh_rules(due_files: Sequence[str], fixed: Sequence[str] = REFRESH_RULES) -> list[str]:
    """The refresh step's rules: the fixed ones, then Read and Edit for each fact file it works on."""
    rules = list(fixed)
    for relative in due_files:
        rules += [f"Read(<store>/{relative})", f"Edit(<store>/{relative})"]
    return rules


def _notes_gained(before: Scan, after: Scan) -> int:
    """The notes in ``after`` that ``before`` did not hold.

    A folder that was not downloaded stands for everything in it, so a note that only became
    readable is none the archive gained.
    """
    known = {*before.files, *before.evicted}
    not_listed = tuple(f"{folder}/" for folder in before.evicted)
    return sum(
        1
        for path in (*after.files, *after.evicted)
        if path.endswith(".md") and path not in known and not path.startswith(not_listed)
    )


def _outcome(record: RunRecord, summary: str | None) -> RunOutcome:
    """What the caller is told of a finished run."""
    if record.state == SUCCEEDED and record.message:
        forgiven = "the curation run succeeded; a step that does not fail it failed, see the review: "
        return RunOutcome(record.state, forgiven + record.message, record, summary)
    return RunOutcome(record.state, record.message or "the curation run succeeded", record, summary)


def _expired_note(expired: int) -> str:
    one = expired == 1
    return (
        f"{expired} {'proposal' if one else 'proposals'} from the sessions got no answer for "
        f"{proposals.EXPIRES_AFTER.days} days and {'waits' if one else 'wait'} no longer"
    )


def _edit_of(fact_file: str | None) -> str:
    return f"your edit of {fact_file}" if fact_file is not None else "an edit that names no fact file"


def _copy_started(copy: Path) -> datetime.datetime | None:
    """When the run that saved this copy started, from the copy's name (``machine_state.memory_copy``)."""
    try:
        return datetime.datetime.strptime(copy.name, "%Y%m%dT%H%M%SZ").replace(tzinfo=datetime.timezone.utc)
    except ValueError:
        return None


def _interrupted_changes(copy: Path, store: Store) -> list[report.Finding]:
    """The review findings for what ``memory/`` holds now against the copy a stopped run saved."""
    started = _copy_started(copy)
    run = f"the interrupted run of {started.astimezone():%Y-%m-%d %H:%M}" if started else "an interrupted run"
    try:
        before, after = memory_guard.Snapshot.load(copy), memory_guard.Snapshot.take(store)
    except (OSError, StoreError) as error:
        text = f"{run} could not be checked: memory/ could not be compared with its copy {copy}: {error}"
        return [report.Finding(RUN, report.ACTION, text)]
    # The lines are shown as the owner reads them: a character that draws nothing stays out of the review.
    records = memory_guard.fact_change_list(before, after)
    findings = [
        report.Finding(RUN, report.ACTION, f"{run}: {without_hidden(change.described())}", _shown_change(change))
        for change in records
    ]
    # The harvest writes lessons in code after the copy was saved, so a changed lesson is not
    # necessarily a model's writing; the owner compares it with the copy. Named, since it stays.
    findings[:0] = [
        report.Finding(RUN, report.ACTION, f"{run}: {with_hidden_written_out(path)} changed since the copy")
        for path in memory_guard.changed_lessons(before, after)
    ]
    problem = memory_guard.unsafe_line(before, after, added_files_stay=True)
    if problem is not None:
        # The file is still there, and its name must be the one the owner finds on disk.
        findings.insert(0, report.Finding(RUN, report.ACTION, f"{run}: {with_hidden_written_out(problem)}"))
    if not findings:
        return []
    check = f"memory/ as it was before that run is in {copy}; check the changes above"
    return [
        *findings,
        report.Finding(RUN, report.ACTION, check, {"kind": memory_guard.COPY, "path": str(copy), "captures": []}),
    ]


def _shown_change(change: memory_guard.FactChange) -> dict[str, object]:
    """The change as data, its lines without the characters that draw nothing, as the review shows them."""
    data = change.as_json()
    for side in ("before", "after"):
        value = data[side]
        if isinstance(value, str):
            data[side] = without_hidden(value)
    return data


def _waits_where_it_is(path: str) -> bool:
    """A file that is not downloaded and that a run can do without: one a session handed in."""
    return path == HANDED_IN or path.startswith(f"{HANDED_IN}/")


def _preflight_paths(started: datetime.datetime) -> list[str]:
    """What the run reads or writes; ``state/integrations/`` belongs to integrations and is never read."""
    this_month = started.date().replace(day=1)
    last_month = (this_month - datetime.timedelta(days=1)).replace(day=1)
    journals = [
        f"{CORPUS}/{month.year:04d}/{month.month:02d}/{journal_name(month.year, month.month)}"
        for month in (last_month, this_month)
    ]
    return [
        STORE_SETTINGS_FILE_NAME,
        PROFILE_FILE_NAME,
        f"{STATE}/core",
        f"{STATE}/addons",
        MEMORY,
        TASKS,
        *journals,
        # Last: on a folder store a download is synchronous, so a capture that never downloads
        # must not use up the time before everything the run needs was asked for.
        INBOX,
    ]
