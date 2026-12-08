"""The day in ``m2b radar --json --day``: the tasks due, today's events and the follow-ups due; and the
pull requests not touched for 30 days, marked as older."""

from __future__ import annotations

import datetime
import json
from typing import Any
from unittest import mock

from m2b.calendar.base import CalendarUnreachableError
from m2b.commands import radar as radar_commands
from m2b.commands.backends import TASKS_BUDGET_SECONDS
from m2b.store.base import StoreError
from m2b.tasks.base import TasksUnreachableError
from test_commands import ms
from test_radar_pulls import REVIEW, RadarPullsTest, pull

DAY = "2026-11-30"


class DayTest(RadarPullsTest):
    def day(self) -> dict[str, Any]:
        part: dict[str, Any] = self.view("--day")["day"]
        return part

    def test_without_the_flag_the_answer_holds_no_day(self) -> None:
        """Covers: B380"""
        self.assertNotIn("day", self.view())

    def test_the_tasks_due_by_the_day_come_with_whether_they_are_overdue(self) -> None:
        """Covers: B380"""
        self.run_command("tasks", "add", "Call Dana", "--due", "2026-11-28")
        self.run_command("tasks", "add", "Send the offer", "--due", DAY)
        self.run_command("tasks", "add", "Book the trip", "--due", "2026-12-05")
        self.run_command("tasks", "add", "Merken? Dana prefers tea", "--notes", "m2b:candidate")

        day = self.day()

        self.assertEqual(day["date"], DAY)
        due = [(task["title"], task["overdue"]) for task in day["tasks"]]
        self.assertEqual(due, [("Call Dana", True), ("Send the offer", False)])
        self.assertIsNone(day["tasks_not_read"])

    def test_the_events_of_the_day_come_from_the_calendar(self) -> None:
        """Covers: B380"""
        start = datetime.datetime.combine(datetime.date.fromisoformat(DAY), datetime.time(9)).astimezone()
        meeting = {"title": "Planning with Acme", "start": ms(start), "end": ms(start) + 3_600_000, "allDay": False}
        state = json.loads(self.calendar_state.read_text(encoding="utf-8"))
        state["events"] = [{**meeting, "calendarId": "CAL-WORK"}]
        self.calendar_state.write_text(json.dumps(state), encoding="utf-8")

        day = self.day()

        (event,) = day["events"]
        self.assertEqual((event["title"], event["all_day"]), ("Planning with Acme", False))
        self.assertIsNone(day["events_not_read"])

    def test_a_machine_without_a_calendar_says_so_and_still_has_its_tasks(self) -> None:
        """Covers: B380"""
        self.configure(calendar={"backend": "none"})

        day = self.day()

        self.assertEqual(day["events"], [])
        self.assertEqual(day["events_not_read"], "no calendar is set up")
        self.assertEqual(day["tasks"], [])

    def test_the_follow_ups_due_are_the_open_waits_whose_day_came(self) -> None:
        """Covers: B380"""
        due = self.added(kind="wait", follow_up="2026-11-29")["id"]
        self.added("--new", kind="wait", follow_up="2026-12-03", who="Sam Okafor", text="The invoice for the shed")

        (follow_up,) = self.day()["follow_ups"]

        self.assertEqual((follow_up["id"], follow_up["follow_up"]), (due, "2026-11-29"))


class DayNotReadTest(DayTest):
    def test_a_task_list_that_cannot_be_read_gives_no_task_and_why_and_the_rest_stands(self) -> None:
        """Covers: B380"""
        due = self.added(kind="wait", follow_up="2026-11-29")["id"]
        for failure in (
            TasksUnreachableError("Reminders did not answer"),
            StoreError("store.json is not on this machine"),
        ):
            with self.subTest(failure=type(failure).__name__):
                with mock.patch.object(radar_commands, "configured_tasks", side_effect=failure):
                    day = self.day()

                self.assertEqual((day["tasks"], day["tasks_not_read"]), ([], str(failure)))
                self.assertEqual([one["id"] for one in day["follow_ups"]], [due])

    def test_a_calendar_that_cannot_be_read_gives_no_event_and_why(self) -> None:
        """Covers: B380"""
        calendar = mock.Mock()
        calendar.events_on_days.side_effect = CalendarUnreachableError("Calendar did not answer in 10 s")
        self.run_command("tasks", "add", "Send the offer", "--due", DAY)

        with mock.patch.object(radar_commands, "configured_calendar", return_value=calendar):
            day = self.day()

        self.assertEqual((day["events"], day["events_not_read"]), ([], "Calendar did not answer in 10 s"))
        self.assertEqual([task["title"] for task in day["tasks"]], ["Send the offer"])


class OlderPullsTest(RadarPullsTest):
    def test_a_pull_request_not_touched_for_30_days_is_older(self) -> None:
        """Covers: B381"""
        old = pull("acme/portal", 3, "Rename the export", updatedAt="2026-10-30T08:00:00Z")
        self.gh([REVIEW, old], [])

        (portal,) = [topic for topic in self.view()["topics"] if topic["topic"] == "Acme portal"]

        review = portal["pull_requests"]["review_requested"]
        self.assertEqual([(one["number"], one["older"]) for one in review], [(12, False), (3, True)])


class DayBudgetTest(DayTest):
    def test_the_task_list_of_the_day_keeps_to_the_budget_of_a_view_that_waits(self) -> None:
        """Covers: B380"""
        seen: list[int | None] = []
        real = radar_commands.configured_tasks

        def remember(config: Any, machine: Any, budget_seconds: int | None = None) -> Any:
            seen.append(budget_seconds)
            return real(config, machine, budget_seconds)

        with mock.patch.object(radar_commands, "configured_tasks", side_effect=remember):
            self.day()

        # The last call is the day's; the one before settles the radar's tasks, as every read does.
        self.assertEqual(seen[-1], TASKS_BUDGET_SECONDS)
