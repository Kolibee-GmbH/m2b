"""A promise with a day and its one task: made or linked when the entry is added, closed with it."""

from __future__ import annotations

import json
from typing import Any

from m2b import cli
from test_radar_entries import QUOTE, RadarCommandTest

DUE = "2026-12-09"


class PromiseTaskTest(RadarCommandTest):
    def promised(self, *extra: str, quote: str = QUOTE) -> dict[str, Any]:
        return self.added(
            "--due", DUE, *extra, kind="promise", quote=quote, who="Kim Lee", text="Send Kim the signed plan"
        )

    def open_tasks(self) -> list[dict[str, Any]]:
        answer: list[dict[str, Any]] = self.run_json("tasks", "list")
        return answer

    def entry(self, entry_id: str) -> dict[str, Any]:
        (found,) = [one for one in self.run_json("radar", "list", "--include-closed") if one["id"] == entry_id]
        return found

    def test_a_promise_with_a_day_gets_one_task_linked_in_the_entry(self) -> None:
        """Covers: B342"""
        entry_id = self.promised()["id"]
        self.promised()

        (task,) = self.open_tasks()
        self.assertEqual((task["title"], task["due"]), ("Send Kim the signed plan", DUE))
        self.assertEqual(self.entry(entry_id)["task"], task["id"])
        self.assertTrue(task["notes"].startswith(f"m2b:radar {entry_id}"))

    def test_an_open_task_whose_capture_holds_the_quote_is_linked_not_doubled(self) -> None:
        """Covers: B342"""
        code, _, err = self.run_command("capture", f"Promised Kim: {QUOTE}", "--follow-up", DUE)
        self.assertEqual(code, cli.EXIT_OK, err)
        (task,) = self.open_tasks()

        entry_id = self.promised()["id"]

        self.assertEqual([one["id"] for one in self.open_tasks()], [task["id"]])
        self.assertEqual(self.entry(entry_id)["task"], task["id"])
        self.assertTrue(task["notes"].startswith("m2b:capture "))

    def test_a_wait_or_a_promise_without_a_day_gets_no_task(self) -> None:
        """Covers: B342"""
        self.added("--follow-up", DUE)
        self.added(kind="promise", quote="I'll call you back", who="Alex Moreau")

        self.assertEqual(self.open_tasks(), [])

    def test_ticking_the_task_closes_the_entry_at_the_next_read(self) -> None:
        """Covers: B342"""
        entry_id = self.promised()["id"]
        (task,) = self.open_tasks()

        self.run_command("tasks", "complete", task["id"])

        entry = self.entry(entry_id)
        self.assertEqual((entry["state"], entry["outcome"]), ("closed", "task completed"))

    def test_dropping_the_task_closes_the_entry_as_dropped(self) -> None:
        """Covers: B342"""
        entry_id = self.promised()["id"]
        (task,) = self.open_tasks()

        self.run_command("tasks", "drop", task["id"])

        entry = self.entry(entry_id)
        self.assertEqual((entry["state"], entry["outcome"]), ("closed", "task dropped"))

    def test_closing_the_entry_completes_its_task(self) -> None:
        """Covers: B342"""
        entry_id = self.promised()["id"]

        code, _, err = self.run_command("radar", "close", entry_id, "--outcome", "sent on Tuesday")

        self.assertEqual(code, cli.EXIT_OK, err)
        self.assertEqual(self.open_tasks(), [])
        self.assertEqual(self.entry(entry_id)["outcome"], "sent on Tuesday")

    def test_reopening_the_entry_reopens_its_task_and_the_next_read_keeps_it_open(self) -> None:
        """Covers: B342"""
        entry_id = self.promised()["id"]
        self.run_command("radar", "close", entry_id, "--outcome", "sent")

        self.run_command("radar", "reopen", entry_id)

        self.assertEqual(self.entry(entry_id)["state"], "open")
        (task,) = self.open_tasks()
        self.assertEqual(self.entry(entry_id)["task"], task["id"])

    def test_a_task_the_radar_made_before_is_found_by_its_marker_not_made_again(self) -> None:
        """Covers: B342"""
        entry_id = self.added(kind="promise", quote=QUOTE, who="Kim Lee", text="Send Kim the signed plan")["id"]
        made = self.run_json("tasks", "add", "Send Kim the signed plan", "--notes", f"m2b:radar {entry_id}")["id"]

        self.run_command("radar", "edit", entry_id, "--due", DUE)

        self.assertEqual([task["id"] for task in self.open_tasks()], [made])
        self.assertEqual(self.entry(entry_id)["task"], made)

    def test_a_linked_task_that_is_gone_is_made_anew_at_the_next_read(self) -> None:
        """Covers: B342"""
        entry_id = self.promised()["id"]
        (gone,) = self.open_tasks()
        self.run_command("tasks", "delete", gone["id"])

        self.run_json("radar", "list")

        (task,) = self.open_tasks()
        self.assertNotEqual(task["id"], gone["id"])
        self.assertEqual((self.entry(entry_id)["task"], self.entry(entry_id)["state"]), (task["id"], "open"))

    def test_a_capture_task_another_entry_names_is_not_linked_twice(self) -> None:
        """Covers: B342"""
        other = "I'll bring the badges on Thursday"
        self.run_command("capture", f"Promised Kim: {QUOTE}. Also: {other}.", "--follow-up", DUE)
        first = self.promised()["id"]
        second = self.promised("--new", quote=other)["id"]

        self.assertEqual(len(self.open_tasks()), 2)
        self.assertNotEqual(self.entry(first)["task"], self.entry(second)["task"])

    def test_a_changed_day_goes_to_the_task_and_no_day_removes_it(self) -> None:
        """Covers: B342"""
        entry_id = self.promised()["id"]

        self.run_command("radar", "edit", entry_id, "--due", "2026-12-11")
        (task,) = self.open_tasks()
        self.assertEqual(task["due"], "2026-12-11")

        self.run_command("radar", "edit", entry_id, "--due", "none")
        self.assertEqual(self.open_tasks(), [])
        entry = self.entry(entry_id)
        self.assertEqual((entry["task"], entry["state"]), (None, "open"))

    def test_no_day_leaves_a_capture_s_own_task_and_only_unlinks_it(self) -> None:
        """Covers: B342"""
        self.run_command("capture", f"Promised Kim: {QUOTE}", "--follow-up", DUE)
        entry_id = self.promised()["id"]

        self.run_command("radar", "edit", entry_id, "--due", "none")

        self.assertEqual(len(self.open_tasks()), 1)
        self.assertIsNone(self.entry(entry_id)["task"])


class UnreachableTasksTest(RadarCommandTest):
    def test_an_unreachable_task_list_fails_nothing_and_the_next_read_makes_the_task(self) -> None:
        """Covers: B342"""
        self.set_up(tasks={"backend": "apple-reminders", "list": "sb-test-inbox"})
        self.reminders_state.write_text(
            json.dumps({"lists": ["sb-test-inbox"], "items": {}, "mode": "garbage"}), encoding="utf-8"
        )

        code, out, err = self.add("--due", DUE, "--json", kind="promise", who="Kim Lee")
        self.assertEqual(code, cli.EXIT_OK, err)
        entry_id = json.loads(out)["id"]

        self.reminders_state.write_text(json.dumps({"lists": ["sb-test-inbox"], "items": {}}), encoding="utf-8")
        (entry,) = self.run_json("radar", "list")
        (task,) = self.run_json("tasks", "list")
        self.assertEqual((entry["id"], entry["task"]), (entry_id, task["id"]))


class RemindersTaskTest(RadarCommandTest):
    def setUp(self) -> None:
        super().setUp()
        self.set_up(tasks={"backend": "apple-reminders", "list": "sb-test-inbox"})

    def test_a_task_whose_id_changed_is_found_again_by_its_marker(self) -> None:
        """Covers: B342"""
        code, out, err = self.add("--due", DUE, "--json", kind="promise", who="Kim Lee")
        self.assertEqual(code, cli.EXIT_OK, err)
        entry_id = json.loads(out)["id"]
        (task,) = self.run_json("tasks", "list")

        code, out, err = self.run_command("tasks", "due", task["id"], "2026-12-12")
        self.assertEqual(code, cli.EXIT_OK, err)

        (moved,) = self.run_json("tasks", "list")
        self.assertNotEqual(moved["id"], task["id"])
        (entry,) = self.run_json("radar", "list")
        self.assertEqual((entry["id"], entry["task"], entry["state"]), (entry_id, moved["id"], "open"))

    def test_a_close_the_list_could_not_take_completes_the_task_at_the_next_read(self) -> None:
        """Covers: B342"""
        code, out, err = self.add("--due", DUE, "--json", kind="promise", who="Kim Lee")
        entry_id = json.loads(out)["id"]
        state = json.loads(self.reminders_state.read_text(encoding="utf-8"))
        self.reminders_state.write_text(json.dumps({**state, "mode": "garbage"}), encoding="utf-8")

        code, _, err = self.run_command("radar", "close", entry_id, "--outcome", "sent")
        self.assertEqual(code, cli.EXIT_OK, err)
        self.reminders_state.write_text(json.dumps(state), encoding="utf-8")

        self.run_json("radar", "list")
        self.assertEqual(self.run_json("tasks", "list"), [])
