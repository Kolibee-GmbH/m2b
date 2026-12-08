"""What the Cockpit reads besides the radar: the last answer of ``m2b radar --json --day``, kept in the
machine's state folder for the tab's first lines, and how the sweep on this machine stands."""

from __future__ import annotations

import datetime
import json
import os
import stat
import unittest
from typing import Any

from m2b.radar import cockpit, sweep_chain
from test_radar_pulls import REVIEW, RadarPullsTest


class CockpitStateTest(RadarPullsTest):
    def kept(self) -> dict[str, Any]:
        found: dict[str, Any] = json.loads(cockpit.cockpit_file(self.machine).read_text(encoding="utf-8"))
        return found

    def progress(self, **fields: Any) -> None:
        self.machine.state_dir.mkdir(parents=True, exist_ok=True)
        payload = {"state": "done", "reason": None, "runs": 1, "sources": {}, **fields}
        sweep_chain.progress_file(self.machine).write_text(json.dumps(payload), encoding="utf-8")


class KeptAnswerTest(CockpitStateTest):
    def test_the_answer_with_the_day_is_kept_whole_with_when_it_was_read_for_the_owner_alone(self) -> None:
        """Covers: B384"""
        self.gh([REVIEW], [])
        before = datetime.datetime.now(datetime.timezone.utc).replace(microsecond=0)

        answer = self.view("--day")

        kept = self.kept()
        self.assertEqual(kept["answer"], answer)
        written = datetime.datetime.fromisoformat(kept["written"])
        self.assertIsNotNone(written.utcoffset())
        self.assertGreaterEqual(written, before)
        mode = stat.S_IMODE(os.stat(cockpit.cockpit_file(self.machine)).st_mode)
        self.assertEqual(mode, 0o600)

    def test_an_answer_without_the_day_or_of_one_topic_is_not_kept(self) -> None:
        """Covers: B384"""
        self.view()
        self.view("--day", "--topic", "Acme Ltd")

        self.assertFalse(cockpit.cockpit_file(self.machine).exists())

    def test_a_state_folder_that_takes_no_file_costs_the_answer_nothing(self) -> None:
        """Covers: B384"""
        cockpit.cockpit_file(self.machine).mkdir(parents=True)

        answer = self.view("--day")

        self.assertIn("day", answer)


class LastGoodPartTest(CockpitStateTest):
    def pulls_of(self, answer: dict[str, Any]) -> list[int]:
        return [pull["number"] for topic in answer["topics"] for pull in topic["pull_requests"]["review_requested"]]

    def test_pull_requests_gh_failed_to_read_are_those_of_the_last_read_that_had_them_with_its_time(self) -> None:
        """Covers: B398"""
        self.gh([REVIEW], [])
        self.view("--day")
        first = self.kept()["written"]
        self.gh([], [], exit_code=1)

        answer = self.view("--day")
        again = self.view("--day")

        stamp = cockpit.read_at(datetime.datetime.fromisoformat(first), datetime.datetime.now().astimezone())
        for each in (answer, again):
            self.assertEqual(self.pulls_of(each), [12])
            self.assertIn({"source": "github", "reason": f"gh failed; shown as read at {stamp}"}, each["not_read"])
            self.assertEqual(each["kept"], {"github": first})
        self.assertEqual(self.kept()["answer"], again)

    def test_a_gh_that_is_missing_or_logged_out_shows_no_pull_requests_of_an_earlier_read(self) -> None:
        """Covers: B398"""
        self.gh([REVIEW], [])
        self.view("--day")
        self.gh([REVIEW], [], exit_code=4)

        answer = self.view("--day")

        self.assertEqual(self.pulls_of(answer), [])
        self.assertIn({"source": "github", "reason": "gh not logged in"}, answer["not_read"])
        self.assertEqual(answer["kept"], {})

    def test_a_kept_file_that_cannot_be_read_keeps_nothing(self) -> None:
        """Covers: B398"""
        self.machine.state_dir.mkdir(parents=True, exist_ok=True)
        cockpit.cockpit_file(self.machine).write_text("not json", encoding="utf-8")
        self.gh([], [], exit_code=1)

        answer = self.view("--day")

        self.assertEqual((self.pulls_of(answer), answer["kept"]), ([], {}))


class LastGoodDayTest(unittest.TestCase):
    """The parts of the day, on answers as ``m2b radar --json --day`` gives them."""

    NOW = datetime.datetime(2026, 11, 30, 11, 0, tzinfo=datetime.timezone(datetime.timedelta(hours=1)))
    WRITTEN = datetime.datetime(2026, 11, 30, 9, 45, tzinfo=datetime.timezone(datetime.timedelta(hours=1)))

    def answer(self, date: str = "2026-11-30", **day: Any) -> dict[str, Any]:
        fields = {"tasks": [], "tasks_not_read": None, "events": [], "events_not_read": None, **day}
        return {"topics": [], "not_read": [], "day": {"date": date, "follow_ups": [], **fields}}

    def merged(self, now: dict[str, Any], before: dict[str, Any]) -> dict[str, Any]:
        return cockpit.with_last_good(now, (before, self.WRITTEN), self.NOW)

    def test_tasks_and_events_that_failed_to_read_are_those_of_the_last_read_of_the_same_day(self) -> None:
        """Covers: B398"""
        task = {"id": "t1", "title": "Pick up the paint", "due": "2026-11-30", "overdue": False}
        event = {"title": "Planning", "start": "2026-11-30T09:00", "end": "2026-11-30T10:00", "all_day": False}
        before = self.answer(tasks=[task], events=[event])

        merged = self.merged(self.answer(tasks_not_read="timed out", events_not_read="denied"), before)

        self.assertEqual((merged["day"]["tasks"], merged["day"]["events"]), ([task], [event]))
        self.assertEqual(merged["day"]["tasks_not_read"], "timed out; shown as read at 09:45")
        self.assertEqual(merged["day"]["events_not_read"], "denied; shown as read at 09:45")
        self.assertEqual(set(merged["kept"]), {"tasks", "events"})

    def test_a_read_of_another_day_or_no_calendar_keeps_nothing_of_the_day(self) -> None:
        """Covers: B398"""
        before = self.answer(
            date="2026-11-29", tasks=[{"id": "t1", "title": "x", "due": "2026-11-29", "overdue": False}]
        )

        other_day = self.merged(self.answer(tasks_not_read="timed out"), before)
        no_calendar = self.merged(
            self.answer(events_not_read=cockpit.NO_CALENDAR), self.answer(events=[{"title": "x"}])
        )

        self.assertEqual((other_day["day"]["tasks"], other_day["kept"]), ([], {}))
        self.assertEqual((no_calendar["day"]["events"], no_calendar["kept"]), ([], {}))

    def test_waiting_sessions_not_checked_are_those_of_the_last_read_under_their_topic(self) -> None:
        """Covers: B398"""
        session = {"name": "invoice-tool", "folder": "/home/alex/invoice-tool"}
        before = {**self.answer(), "topics": [{"topic": "Acme Ltd", "sessions": [session]}]}
        now = {**self.answer(), "not_read": [{"source": "sessions", "reason": cockpit.SESSIONS_NOT_CHECKED}]}

        merged = self.merged(now, before)

        (topic,) = merged["topics"]
        self.assertEqual((topic["topic"], topic["sessions"], topic["promise"]), ("Acme Ltd", [session], []))
        self.assertEqual(merged["not_read"][0]["reason"], f"{cockpit.SESSIONS_NOT_CHECKED}; shown as read at 09:45")

    def test_an_earlier_day_is_named_with_its_date(self) -> None:
        """Covers: B398"""
        self.assertEqual(cockpit.read_at(self.WRITTEN - datetime.timedelta(days=1), self.NOW), "2026-11-29 09:45")


class SweepStateTest(CockpitStateTest):
    def test_a_machine_that_never_swept_says_no_sweep(self) -> None:
        """Covers: B385"""
        self.assertEqual(
            self.view()["sweep"], {"running": False, "state": None, "reason": None, "started": None, "updated": None}
        )

    def test_the_last_sweep_says_how_it_ended_and_when(self) -> None:
        """Covers: B385"""
        self.progress(
            state="failed",
            reason="a usage limit",
            started="2026-11-30T08:00:00+00:00",
            updated="2026-11-30T08:02:00+00:00",
        )

        self.assertEqual(
            self.view()["sweep"],
            {
                "running": False,
                "state": "failed",
                "reason": "a usage limit",
                "started": "2026-11-30T08:00:00+00:00",
                "updated": "2026-11-30T08:02:00+00:00",
            },
        )

    def test_a_sweep_that_holds_the_lock_runs(self) -> None:
        """Covers: B385"""
        self.progress(state="running", started="2026-11-30T08:00:00+00:00", updated="2026-11-30T08:00:00+00:00")
        lock = sweep_chain.chain_lock(self.machine)
        self.assertTrue(lock.acquire())
        try:
            sweep = self.view()["sweep"]
        finally:
            lock.release()

        self.assertEqual((sweep["running"], sweep["state"]), (True, "running"))

    def test_a_sweep_that_says_running_without_the_lock_stopped_without_saying_how(self) -> None:
        """Covers: B385"""
        self.progress(state="running", started="2026-11-30T08:00:00+00:00", updated="2026-11-30T08:00:00+00:00")

        sweep = self.view()["sweep"]

        self.assertEqual((sweep["running"], sweep["state"]), (False, "failed"))
        self.assertEqual(sweep["reason"], sweep_chain.STOPPED_UNSAID)

    def test_a_progress_file_that_cannot_be_read_says_no_sweep(self) -> None:
        """Covers: B385"""
        self.machine.state_dir.mkdir(parents=True, exist_ok=True)
        sweep_chain.progress_file(self.machine).write_text("not json", encoding="utf-8")

        self.assertEqual(self.view()["sweep"]["state"], None)
