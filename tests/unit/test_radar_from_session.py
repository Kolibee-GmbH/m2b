"""A session's tool adds to the radar and closes its entries: ``m2b radar from-session -``."""

from __future__ import annotations

import io
import json
from typing import Any
from unittest import mock

from m2b import cli
from m2b.radar import from_session, sweep_run
from test_handed_in import HandedInFixture
from test_radar_entries import ACME
from test_session_places import SESSION, answer
from test_sessions import at, typed

SAID = "I'll have the slides to you by Monday"
SLIDES = {"action": "add", "kind": "promise", "who": "Kim Lee", "text": "The slides", "session": SESSION}


class FromSessionTest(HandedInFixture):
    def setUp(self) -> None:
        super().setUp()
        self.set_up(calendar="none", radar={"add": True})
        (self.store_root / "memory").mkdir(exist_ok=True)
        (self.store_root / "memory" / "MEMORY.md").write_text(f"# Memory\n\n## Facts\n\n{ACME}", encoding="utf-8")
        self.environ.pop("CLAUDECODE", None)

    def call(self, **given: Any) -> tuple[int, str, str]:
        as_bytes = json.dumps({**SLIDES, **given}).encode("utf-8")
        with mock.patch("sys.stdin", io.TextIOWrapper(io.BytesIO(as_bytes), encoding="utf-8")):
            return self.run_command("radar", "from-session", "-")

    def entries(self) -> list[dict[str, Any]]:
        answer: list[dict[str, Any]] = self.run_json("radar", "list", "--include-closed")
        return answer


class AddTest(FromSessionTest):
    def test_words_the_person_wrote_give_a_quoted_entry_from_the_session(self) -> None:
        """Covers: B338"""
        self.session(*self.read_notes(f"Alex wrote: {SAID}."))

        code, out, err = self.call(quote=SAID, topic="acme ltd")

        self.assertEqual(code, cli.EXIT_OK, err)
        (entry,) = self.entries()
        self.assertEqual(out, f"added {entry['id']}\n")
        self.assertEqual(
            (entry["level"], entry["source"], entry["quotes"], entry["topic"]),
            ("quoted", "session", [SAID], "Acme Ltd"),
        )

    def test_words_that_stand_only_in_claudes_answer_give_no_entry_and_ask_for_the_yes(self) -> None:
        """Covers: B338"""
        self.session(typed("what does the screenshot say?", at(9)), answer(f"It says: {SAID}.", at(9, 1)))

        code, _, err = self.call(quote=SAID)

        self.assertEqual(code, cli.EXIT_PROBLEM)
        self.assertIn("stand only in your own answer", err)
        self.assertIn("confirmed: true", err)
        self.assertNotIn(SAID, err)
        self.assertEqual(self.entries(), [])

    def test_a_quote_the_check_refuses_turns_into_the_question_for_the_yes(self) -> None:
        """Covers: B338"""
        self.session(typed("anything", at(9)))

        code, _, err = self.call(quote=SAID)

        self.assertEqual(code, cli.EXIT_PROBLEM)
        self.assertIn("do not stand in this session", err)
        self.assertIn("ask the person whether it holds", err)

    def test_the_yes_gives_a_confirmed_entry_and_never_comes_from_a_shell_of_a_session(self) -> None:
        """Covers: B339"""
        self.session(typed("anything", at(9)))

        code, _, err = self.call(confirmed=True, quote=None)
        self.assertEqual(code, cli.EXIT_OK, err)
        self.assertEqual([entry["level"] for entry in self.entries()], ["confirmed"])

        self.environ["CLAUDECODE"] = "1"
        code, _, err = self.call(confirmed=True, quote=None, text="Another thing", who="Dana Whitfield")
        self.assertEqual(code, cli.EXIT_PROBLEM)
        self.assertIn("never from a session's shell", err)

    def test_the_eleventh_entry_of_a_session_is_refused(self) -> None:
        """Covers: B338"""
        self.session(typed("anything", at(9)))
        for number in range(from_session.PER_SESSION):
            code, _, err = self.call(confirmed=True, quote=None, who=f"Person {number}", text=f"Thing {number}")
            self.assertEqual(code, cli.EXIT_OK, err)

        code, _, err = self.call(confirmed=True, quote=None, who="One more person", text="One more thing")

        self.assertEqual(code, cli.EXIT_PROBLEM)
        self.assertIn(f"added {from_session.PER_SESSION} entries", err)

    def test_off_until_the_owner_turns_it_on_and_no_session_turns_it_on(self) -> None:
        """Covers: B338"""
        self.set_up(calendar="none")
        self.session(typed(SAID, at(9)))

        code, _, err = self.call(quote=SAID)
        self.assertEqual(code, cli.EXIT_PROBLEM)
        self.assertIn("radar.add", err)

        self.environ["CLAUDECODE"] = "1"
        code, _, err = self.run_command("settings", "set", "radar.add", "true")
        self.assertEqual(code, cli.EXIT_USAGE)
        self.assertIn("no session turns that on", err)

    def test_a_topic_the_distillate_lacks_is_refused(self) -> None:
        """Covers: B338"""
        self.session(typed(SAID, at(9)))

        code, _, err = self.call(quote=SAID, topic="Nowhere Inc")

        self.assertEqual(code, cli.EXIT_PROBLEM)
        self.assertIn("topic is a topic of the distillate", err)


class FormTest(FromSessionTest):
    def test_a_quote_or_evidence_in_the_form_of_a_proposal_only(self) -> None:
        """Covers: B338"""
        self.session(typed(f"{SAID}, said Kim; thanks", at(9)))

        for given, problem in (
            ({"quote": "Monday"}, "at least 3 words"),
            ({"quote": SAID, "text": "The slides \u202e"}, "hides or reorders"),
            ({"quote": SAID, "text": "token sk-ant-api03-" + "x" * 40}, "credential"),
            (
                {"action": "close", "id": "promise-000000000000", "outcome": "sent", "evidence": "thanks"},
                "at least 3 words",
            ),
        ):
            with self.subTest(given=given):
                code, _, err = self.call(**given)
                self.assertEqual(code, cli.EXIT_PROBLEM)
                self.assertIn(problem, err)
        self.assertEqual(self.entries(), [])

    def test_a_session_in_work_m2b_does_not_read_adds_nothing_even_with_the_yes(self) -> None:
        """Covers: B338"""
        self.set_up(calendar="none", radar={"add": True}, distillate={"skip_under": [str(self.shed)]})
        self.session(*self.read_notes(f"Alex wrote: {SAID}."))

        for given in ({"quote": SAID}, {"confirmed": True}):
            with self.subTest(given=given):
                code, _, err = self.call(**given)
                self.assertEqual(code, cli.EXIT_PROBLEM)
                self.assertIn("a folder m2b does not read", err)
                self.assertNotIn("confirmed: true", err)
        self.assertEqual(self.entries(), [])


class SourceTest(FromSessionTest):
    """A sweep reads a source the owner listed: the entry names that source and when the words were
    written there, which the radar holds against how far the owner's own messages were read."""

    WRITTEN = "2026-03-02T14:02:00+01:00"

    def setUp(self) -> None:
        super().setUp()
        (self.store_root / "radar").mkdir(exist_ok=True)
        (self.store_root / "radar" / "sources.md").write_text("## Mail\n\nRead mail/ with Read.\n", encoding="utf-8")

    def test_an_entry_names_its_source_and_when_the_words_were_written_there(self) -> None:
        """Covers: B338"""
        self.session(*self.read_notes(f"From: Kim Lee\n\n{SAID}."))

        code, _, err = self.call(quote=SAID, source="mail", at=self.WRITTEN)

        self.assertEqual(code, cli.EXIT_OK, err)
        (entry,) = self.entries()
        self.assertEqual((entry["source"], entry["level"]), ("mail", "quoted"))
        self.assertEqual(entry["at"], "2026-03-02T14:02:00+01:00")

    def test_a_source_the_list_lacks_or_a_time_without_its_source_or_later_than_the_reading_is_refused(self) -> None:
        """Covers: B338"""
        self.session(*self.read_notes(f"From: Kim Lee\n\n{SAID}."))
        not_listed = "source is a source of radar/sources.md"
        cases = [
            (not_listed, dict(source="chat", at=self.WRITTEN)),
            (not_listed, dict(source="session", at=self.WRITTEN)),
            ("when the words were written", dict(source="mail")),
            ("goes with its source", dict(at=self.WRITTEN)),
            ("after the session read", dict(source="mail", at="2026-03-04T10:00:00+00:00")),
            ("with its offset", dict(source="mail", at="2026-03-02T14:02:00")),
        ]
        for expected, given in cases:
            with self.subTest(given):
                code, _, err = self.call(quote=SAID, **given)
                self.assertEqual(code, cli.EXIT_PROBLEM)
                self.assertIn(expected, err)
                self.assertNotIn(SAID, err)
        self.assertEqual(self.entries(), [])

    def test_a_close_takes_when_its_evidence_was_written_in_the_source(self) -> None:
        """Covers: B339"""
        self.session(
            *self.read_notes(f"From: Kim Lee\n\n{SAID}.\n\nFrom: Dana\n\nThe test plan is approved, go ahead.")
        )
        self.call(quote=SAID, source="mail", at=self.WRITTEN)
        (entry,) = self.entries()

        code, _, err = self.call(
            action="close",
            id=entry["id"],
            outcome="approved",
            evidence="The test plan is approved",
            source="mail",
            at="2026-03-03T08:30:00+01:00",
        )

        self.assertEqual(code, cli.EXIT_OK, err)
        (closed,) = self.entries()
        self.assertEqual(closed["evidence_at"], "2026-03-03T08:30:00+01:00")


class PromiseTaskTest(FromSessionTest):
    def test_a_promise_with_a_day_from_the_tool_gets_its_task_and_closing_it_completes_it(self) -> None:
        """Covers: B342"""
        self.session(*self.read_notes(f"Alex wrote: {SAID}."))

        code, _, err = self.call(quote=SAID, due="2026-03-09")

        self.assertEqual(code, cli.EXIT_OK, err)
        (entry,) = self.entries()
        (task,) = self.run_json("tasks", "list")
        self.assertEqual((entry["task"], task["due"]), (task["id"], "2026-03-09"))

        self.session(*self.read_notes(f"Alex wrote: {SAID}.\n\nKim: got the slides, thanks"))
        code, _, err = self.call(action="close", id=entry["id"], outcome="sent", evidence="got the slides, thanks")

        self.assertEqual(code, cli.EXIT_OK, err)
        self.assertEqual(self.run_json("tasks", "list"), [])


class CloseTest(FromSessionTest):
    def test_an_entry_closes_with_words_that_stand_in_the_session_or_with_the_yes(self) -> None:
        """Covers: B339"""
        self.session(typed(SAID, at(9)), typed("Kim wrote back: thanks, got the slides today", at(10)))
        self.call(quote=SAID)
        (entry,) = self.entries()

        code, _, err = self.call(action="close", id=entry["id"], outcome="sent", evidence="the slides are with you")
        self.assertEqual(code, cli.EXIT_PROBLEM)
        self.assertIn("entry not closed", err)

        code, out, err = self.call(action="close", id=entry["id"], outcome="sent", evidence="got the slides today")
        self.assertEqual((code, out), (cli.EXIT_OK, f"closed {entry['id']}\n"), err)
        (closed,) = self.entries()
        self.assertEqual((closed["state"], closed["evidence"]), ("closed", "got the slides today"))

        self.run_command("radar", "reopen", entry["id"])
        code, _, err = self.call(
            action="close", id=entry["id"], outcome="sent", confirmed=True, evidence="unchecked words"
        )
        self.assertEqual(code, cli.EXIT_OK, err)
        (closed,) = self.entries()
        self.assertIsNone(closed["evidence"])

    def test_a_close_refused_says_entry_not_closed(self) -> None:
        """Covers: B339"""
        self.environ["CLAUDECODE"] = "1"

        code, _, err = self.call(action="close", id="promise-000000000000", outcome="sent", confirmed=True)

        self.assertEqual(code, cli.EXIT_PROBLEM)
        self.assertTrue(err.startswith("m2b: entry not closed:") or "entry not closed:" in err, err)


class SweepRunTest(FromSessionTest):
    """A sweep run m2b started adds whatever radar.add says, and only it."""

    def setUp(self) -> None:
        super().setUp()
        self.set_up(calendar="none", radar={"add": False})
        self.folder = sweep_run.sweep_folder(self.machine)
        self.folder.mkdir(parents=True)

    def worked_in(self, folder: str) -> None:
        records = self.read_notes(f"Alex wrote: {SAID}.")
        self.session(*[{**record, "cwd": folder} for record in records])

    def test_a_marked_run_in_m2bs_folder_for_sweeps_adds_with_radar_add_off(self) -> None:
        """Covers: B358"""
        self.worked_in(str(self.folder))
        self.environ[sweep_run.SWEEP_RUN_VARIABLE] = "1"
        code, _, err = self.call(quote=SAID)
        self.assertEqual(code, cli.EXIT_OK, err)
        self.assertEqual(len(self.entries()), 1)

    def test_the_mark_in_a_session_that_worked_elsewhere_adds_nothing(self) -> None:
        """Covers: B358"""
        self.worked_in(str(self.shed))
        self.environ[sweep_run.SWEEP_RUN_VARIABLE] = "1"
        code, _, err = self.call(quote=SAID)
        self.assertEqual(code, cli.EXIT_PROBLEM)
        self.assertIn("radar.add", err)
        self.assertEqual(self.entries(), [])

    def test_the_mark_set_in_a_sessions_shell_adds_nothing(self) -> None:
        """Covers: B358"""
        self.worked_in(str(self.folder))
        self.environ[sweep_run.SWEEP_RUN_VARIABLE] = "1"
        self.environ["CLAUDECODE"] = "1"
        code, _, err = self.call(quote=SAID)
        self.assertEqual(code, cli.EXIT_PROBLEM)
        self.assertIn("radar.add", err)
        self.assertEqual(self.entries(), [])

    def test_m2bs_folder_for_sweeps_without_the_mark_adds_nothing(self) -> None:
        """Covers: B358"""
        self.worked_in(str(self.folder))
        code, _, err = self.call(quote=SAID)
        self.assertEqual(code, cli.EXIT_PROBLEM)
        self.assertIn("radar.add", err)


class NoWritingCommandsInASweepRunTest(FromSessionTest):
    """Covers: B358"""

    def test_a_sweep_run_adds_edits_reopens_and_closes_only_through_the_tool(self) -> None:
        self.environ[sweep_run.SWEEP_RUN_VARIABLE] = "1"
        for words in (
            ("radar", "add", "--kind", "ask", "--who", "Kim Lee", "--text", "x", "--quote", SAID),
            ("radar", "edit", "ask-000000000000", "--text", "y"),
            ("radar", "reopen", "ask-000000000000"),
            ("radar", "close", "ask-000000000000", "--outcome", "done"),
        ):
            with self.subTest(command=words[1]):
                code, _, err = self.run_command(*words)
                self.assertEqual(code, cli.EXIT_PROBLEM, err)
                self.assertIn("sweep run", err)
        self.assertEqual(self.entries(), [])
