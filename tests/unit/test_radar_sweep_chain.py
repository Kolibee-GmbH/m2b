"""The driver of a sweep: runs one after another until every source is read to its moment."""

from __future__ import annotations

import datetime
import json
import os
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any
from unittest import mock

from m2b.radar import sweep_chain, sweep_run
from m2b.radar.sources import Sources, SourcesError
from m2b.radar.sweep_run import SweepRun
from test_radar_entries import RadarCommandTest

SOURCES = """# Sources

## Mail

Read the inbox.
Tools: mcp__acme_mail__list_messages

## Chat

Read the team chat.
Tools: mcp__acme_chat__get_thread

## Wiki

Read the wiki.
Tools: mcp__acme_wiki__*
"""
START = datetime.datetime(2026, 12, 7, 9, 0, tzinfo=datetime.timezone(datetime.timedelta(hours=1)))
SESSION = "5d1e2f3a-0000-4b6c-9d7e-8f9a0b1c2d3e"
OTHER = "6e2f3a4b-0000-4b6c-9d7e-8f9a0b1c2d3e"
FINE = SweepRun(None, 40.0, 11, 0.5, (), SESSION)

# What one fake run does to the cursors: per source, (more, failed), or None to leave it.
Step = Mapping[str, "tuple[int, str | None] | None"]


class ChainCase(RadarCommandTest):
    """A store with three sources and fake runs that move their cursors."""

    def setUp(self) -> None:
        super().setUp()
        (self.store_root / "radar" / "sources.md").write_text(SOURCES, encoding="utf-8")
        self.commands: list[list[str]] = []
        self.environments: list[Mapping[str, str]] = []
        self.seconds = 0.0
        self.pass_fds: list[Sequence[int]] = []
        self.claude = self.home.parent / "claude-config"
        self.keep = False

    def clock(self) -> float:
        return self.seconds

    def runs(self, *steps: tuple[Step, SweepRun]) -> sweep_chain.RunOne:
        plan = list(steps)

        def run(
            command: Sequence[str], environ: Mapping[str, str], timeout: float, pass_fds: Sequence[int]
        ) -> SweepRun:
            self.commands.append(list(command))
            self.pass_fds.append(pass_fds)
            self.environments.append(environ)
            moves, outcome = plan.pop(0)
            sources = Sources(self.store)
            for slug, move in moves.items():
                if move is None:
                    continue
                more, failed = move
                if failed is not None:
                    sources.fail(slug, failed)
                else:
                    reading = START + datetime.timedelta(minutes=len(self.commands))
                    sources.check(slug, reading, reading, more)
            self.seconds += outcome.seconds
            return outcome

        return run

    def chain(self, *steps: tuple[Step, SweepRun]) -> sweep_chain.ChainEnd:
        return sweep_chain.run_chain(
            self.store,
            self.machine,
            {"PATH": "/usr/bin", "CLAUDE_CONFIG_DIR": str(self.claude)},
            "claude",
            self.runs(*steps),
            self.clock,
            lambda: START,
            keep_transcripts=self.keep,
        )

    def progress(self) -> dict[str, Any]:
        found: dict[str, Any] = json.loads(sweep_chain.progress_file(self.machine).read_text(encoding="utf-8"))
        return found

    def events(self) -> list[dict[str, Any]]:
        folder = sweep_chain.events_folder(self.machine)
        return [json.loads(path.read_text(encoding="utf-8")) for path in sorted(folder.glob("*.json"))]


class SweepChainTest(ChainCase):
    """Covers: B361"""

    def test_one_run_that_reads_every_source_to_its_moment_ends_the_chain(self) -> None:
        end = self.chain(({"mail": (0, None), "chat": (0, None)}, FINE))
        self.assertEqual((sweep_chain.DONE, 1), (end.state, end.runs))
        self.assertEqual(1, len(self.commands))
        self.assertEqual(sweep_chain.DONE, self.progress()["state"])

    def test_runs_follow_while_a_source_has_items_left(self) -> None:
        end = self.chain(
            ({"mail": (12, None), "chat": (0, None)}, FINE),
            ({"mail": (0, None), "chat": (0, None)}, FINE),
        )
        self.assertEqual((sweep_chain.DONE, 2), (end.state, end.runs))

    def test_the_bound_of_runs_ends_the_chain_and_says_what_is_behind_since_when(self) -> None:
        steps = [({"mail": (5, None), "chat": (0, None)}, FINE)] * sweep_chain.MAX_RUNS
        end = self.chain(*steps)
        self.assertEqual((sweep_chain.BEHIND, sweep_chain.MAX_RUNS), (end.state, end.runs))
        mail = self.progress()["sources"]["mail"]
        self.assertEqual(5, mail["more"])
        self.assertIsNotNone(mail["read_until"])
        self.assertIn("mail", end.reason or "")

    def test_the_bound_of_time_ends_the_chain_and_a_run_gets_only_the_time_left(self) -> None:
        slow = SweepRun(None, sweep_chain.CHAIN_SECONDS - 60, 30, 2.0, ())
        end = self.chain(({"mail": (5, None), "chat": (0, None)}, slow), ({"mail": (5, None)}, FINE))
        self.assertEqual(sweep_chain.BEHIND, end.state)
        self.assertEqual(1, len(self.commands))

    def test_a_source_that_failed_stops_and_the_others_go_on(self) -> None:
        end = self.chain(
            ({"mail": (0, "the connector is signed out"), "chat": (8, None)}, FINE),
            ({"chat": (0, None)}, FINE),
        )
        self.assertEqual((sweep_chain.DONE, 2), (end.state, end.runs))
        second_allowed = self.commands[1]
        self.assertNotIn("mcp__acme_mail__list_messages", second_allowed)
        stopped = json.loads(self.environments[1][sweep_chain.STOPPED_VARIABLE])
        self.assertEqual({"mail", "wiki"}, set(stopped))
        self.assertIn("signed out", self.progress()["sources"]["mail"]["failed"])

    def test_a_source_whose_tool_was_denied_stops(self) -> None:
        denied = SweepRun(None, 40.0, 11, 0.5, ("mcp__acme_chat__get_thread",))
        end = self.chain(({"mail": (0, None), "chat": (3, None)}, denied))
        self.assertEqual(sweep_chain.DONE, end.state)
        self.assertIn("mcp__acme_chat__get_thread", self.progress()["sources"]["chat"]["stopped"])

    def test_a_source_refused_for_its_tools_line_is_never_read_and_says_why(self) -> None:
        self.chain(({"mail": (0, None), "chat": (0, None)}, FINE))
        self.assertNotIn("mcp__acme_wiki__*", self.commands[0])
        self.assertIn("wildcard", self.progress()["sources"]["wiki"]["stopped"])

    def test_a_run_that_fails_ends_the_chain_with_its_reason(self) -> None:
        failed = SweepRun("the run failed (error_during_execution): usage limit reached", 3.0, 1, 0.0, ())
        end = self.chain(({}, failed))
        self.assertEqual(sweep_chain.FAILED, end.state)
        self.assertIn("usage limit", end.reason or "")
        self.assertEqual(sweep_chain.FAILED, self.progress()["state"])

    def test_every_source_failing_in_a_run_ends_the_chain_failed(self) -> None:
        end = self.chain(({"mail": (0, "signed out"), "chat": (0, "signed out")}, FINE))
        self.assertEqual(sweep_chain.FAILED, end.state)
        self.assertIn("no source can be read", end.reason or "")

    def test_a_chain_stopped_by_an_exception_leaves_its_progress_failed(self) -> None:
        def broken(
            command: Sequence[str], environ: Mapping[str, str], timeout: float, pass_fds: Sequence[int]
        ) -> SweepRun:
            raise KeyboardInterrupt

        with self.assertRaises(KeyboardInterrupt):
            sweep_chain.run_chain(
                self.store,
                self.machine,
                {"CLAUDE_CONFIG_DIR": str(self.claude)},
                "claude",
                broken,
                self.clock,
                lambda: START,
            )
        self.assertEqual(sweep_chain.FAILED, self.progress()["state"])
        self.assertIn("KeyboardInterrupt", self.progress()["reason"])

    def test_a_cursor_that_cannot_be_read_ends_the_chain_failed_with_its_start_written(self) -> None:
        """Covers: B368"""
        cursor = self.store_root / "radar" / "checked" / "mail.json"
        cursor.parent.mkdir(parents=True, exist_ok=True)
        cursor.write_text("{not json", encoding="utf-8")

        with self.assertRaises(SourcesError):
            self.chain(({"mail": (0, None), "chat": (0, None)}, FINE))

        self.assertEqual([], self.commands)
        progress = self.progress()
        self.assertEqual((progress["state"], progress["started"]), (sweep_chain.FAILED, START.isoformat()))
        self.assertIsNotNone(progress["sources"]["mail"]["failed"])

    def test_each_run_is_handed_the_chains_lock(self) -> None:
        self.chain(({"mail": (0, None), "chat": (0, None)}, FINE))
        self.assertEqual(1, len(self.pass_fds[0]))

    def test_a_run_that_moved_no_source_ends_the_chain(self) -> None:
        end = self.chain(({}, FINE))
        self.assertEqual(sweep_chain.FAILED, end.state)
        self.assertIn("moved no source", end.reason or "")

    def test_every_source_stopped_starts_no_run(self) -> None:
        (self.store_root / "radar" / "sources.md").write_text(
            "# Sources\n\n## Wiki\n\nRead it.\nTools: mcp__acme_wiki__*\n", encoding="utf-8"
        )
        end = self.chain()
        self.assertEqual((sweep_chain.FAILED, 0), (end.state, end.runs))
        self.assertEqual([], self.commands)

    def test_each_run_writes_its_event(self) -> None:
        self.chain(({"mail": (4, None), "chat": (0, None)}, FINE), ({"mail": (0, None)}, FINE))
        events = self.events()
        self.assertEqual(2, len(events))
        self.assertEqual(
            {"seconds": 40.0, "outcome": "ok", "turns": 11, "cost_usd": 0.5},
            {key: events[0][key] for key in ("seconds", "outcome", "turns", "cost_usd")},
        )
        self.assertIn("open_entries_before", events[0])
        self.assertIn("open_entries_after", events[0])

    def test_runs_are_marked_and_run_in_m2bs_folder_for_sweeps(self) -> None:
        self.chain(({"mail": (0, None), "chat": (0, None)}, FINE))
        self.assertEqual("1", sweep_run.sweep_environment(self.environments[0])[sweep_run.SWEEP_RUN_VARIABLE])

    def test_a_second_chain_while_one_holds_the_lock_starts_nothing(self) -> None:
        lock = sweep_chain.chain_lock(self.machine)
        self.assertTrue(lock.acquire())
        try:
            with self.assertRaises(sweep_chain.ChainRunningError):
                self.chain(({"mail": (0, None)}, FINE))
        finally:
            lock.release()
        self.assertEqual([], self.commands)


class SweepTranscriptsTest(ChainCase):
    """Covers: B364"""

    def transcripts(self) -> Path:
        return sweep_run.transcripts_folder(self.machine, {"CLAUDE_CONFIG_DIR": str(self.claude)})

    def transcript(self, session: str, days_old: float = 0.0) -> Path:
        """A run's transcript and its folder of tool results, written ``days_old`` before the chain starts."""
        folder = self.transcripts()
        results = folder / session / "tool-results"
        results.mkdir(parents=True, exist_ok=True)
        (results / "toolu_01.txt").write_text("a long mail with its quoted history\n", encoding="utf-8")
        path = folder / f"{session}.jsonl"
        path.write_text('{"type": "user"}\n', encoding="utf-8")
        moment = (START - datetime.timedelta(days=days_old)).timestamp()
        for each in (path, folder / session, results, results / "toolu_01.txt"):
            os.utime(each, (moment, moment))
        return path

    def test_the_folder_is_claude_codes_for_the_sweep_folder_as_it_resolves(self) -> None:
        key = "".join(c if c.isalnum() else "-" for c in os.path.realpath(sweep_run.sweep_folder(self.machine)))
        self.assertEqual(self.claude / "projects" / key, self.transcripts())

    def test_a_clean_runs_transcript_and_its_tool_results_are_removed(self) -> None:
        mine = self.transcript(SESSION)
        other = self.transcript(OTHER)
        self.chain(({"mail": (0, None), "chat": (0, None)}, FINE))
        self.assertFalse(mine.exists())
        self.assertFalse((self.transcripts() / SESSION).exists())
        self.assertTrue(other.exists())

    def test_with_keep_sweep_transcripts_a_clean_runs_transcript_stays(self) -> None:
        self.keep = True
        mine = self.transcript(SESSION)
        old = self.transcript(OTHER, days_old=30)
        self.chain(({"mail": (0, None), "chat": (0, None)}, FINE))
        self.assertTrue(mine.exists())
        self.assertTrue(old.exists())

    def test_a_failed_runs_transcript_stays(self) -> None:
        mine = self.transcript(SESSION)
        failed = SweepRun("the run failed (error_during_execution): usage limit reached", 3.0, 1, 0.0, (), SESSION)
        self.chain(({}, failed))
        self.assertTrue(mine.exists())

    def test_a_run_that_named_no_session_removes_nothing(self) -> None:
        other = self.transcript(OTHER)
        self.chain(({"mail": (0, None), "chat": (0, None)}, SweepRun(None, 40.0, 11, 0.5, ())))
        self.assertTrue(other.exists())

    def test_a_chain_starts_by_removing_what_is_older_than_seven_days(self) -> None:
        old = self.transcript(OTHER, days_old=8)
        recent = self.transcript("7f3a4b5c-0000-4b6c-9d7e-8f9a0b1c2d3e", days_old=6)
        stray = self.transcripts() / "8a4b5c6d-0000-4b6c-9d7e-8f9a0b1c2d3e"
        stray.mkdir()
        moment = (START - datetime.timedelta(days=9)).timestamp()
        os.utime(stray, (moment, moment))
        (self.transcripts() / "notes.txt").write_text("not a transcript\n", encoding="utf-8")
        os.utime(self.transcripts() / "notes.txt", (moment, moment))
        self.chain(({"mail": (0, None), "chat": (0, None)}, FINE))
        self.assertFalse(old.exists())
        self.assertFalse((self.transcripts() / OTHER).exists())
        self.assertFalse(stray.exists())
        self.assertTrue(recent.exists())
        self.assertTrue((self.transcripts() / "notes.txt").exists())

    def test_without_claude_codes_folder_for_sweeps_nothing_is_removed_and_the_chain_runs(self) -> None:
        end = self.chain(({"mail": (0, None), "chat": (0, None)}, FINE))
        self.assertEqual(sweep_chain.DONE, end.state)
        self.assertFalse(self.transcripts().exists())


class StoppedSourcesInTheSweepTest(RadarCommandTest):
    """Covers: B361"""

    def setUp(self) -> None:
        super().setUp()
        (self.store_root / "radar" / "sources.md").write_text(SOURCES, encoding="utf-8")

    def sources(self) -> dict[str, Any]:
        code, out, err = self.run_command("radar", "sweep")
        self.assertEqual(0, code, err)
        return {source["slug"]: source for source in json.loads(out)["sources"]}

    def test_a_run_of_the_chain_finds_the_stopped_sources_refused_with_why(self) -> None:
        self.environ[sweep_run.SWEEP_RUN_VARIABLE] = "1"
        self.environ[sweep_chain.STOPPED_VARIABLE] = json.dumps({"mail": "it could not be read: signed out"})
        found = self.sources()
        self.assertIn("signed out", found["mail"]["refused"])
        self.assertIsNone(found["chat"]["refused"])

    def test_outside_a_sweep_run_the_list_of_stopped_sources_counts_for_nothing(self) -> None:
        self.environ[sweep_chain.STOPPED_VARIABLE] = json.dumps({"mail": "x"})
        self.assertIsNone(self.sources()["mail"]["refused"])


class DetachTest(RadarCommandTest):
    """Covers: B362"""

    def test_detach_starts_the_chain_in_its_own_session_and_returns(self) -> None:
        with mock.patch("m2b.radar.sweep_chain.subprocess.Popen") as popen:
            popen.return_value.pid = 4242
            code, out, err = self.run_command("radar", "sweep", "--detach")
        self.assertEqual(0, code, err)
        argv = popen.call_args.args[0]
        self.assertEqual(["radar", "sweep", "--chain"], argv[-3:])
        self.assertTrue(popen.call_args.kwargs["start_new_session"])
        self.assertIn("4242", out)
        self.assertIn(sweep_chain.PROGRESS_FILE, out)

    def test_a_start_while_a_chain_runs_starts_nothing_and_names_it(self) -> None:
        lock = sweep_chain.chain_lock(self.machine)
        self.assertTrue(lock.acquire())
        try:
            with mock.patch("m2b.radar.sweep_chain.subprocess.Popen") as popen:
                code, out, _ = self.run_command("radar", "sweep", "--detach")
        finally:
            lock.release()
        self.assertEqual(0, code)
        popen.assert_not_called()
        self.assertIn("already running", out)

    def test_a_sweep_run_starts_no_chain(self) -> None:
        self.environ[sweep_run.SWEEP_RUN_VARIABLE] = "1"
        with mock.patch("m2b.radar.sweep_chain.subprocess.Popen") as popen:
            code, _, _ = self.run_command("radar", "sweep", "--detach")
        self.assertEqual(1, code)
        popen.assert_not_called()
