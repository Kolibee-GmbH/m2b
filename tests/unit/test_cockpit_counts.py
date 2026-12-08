"""The Cockpit's counts on this machine: the tab opened, each jump to the Cockpit, each run of a sweep,
one file an event in the state folder, and ``m2b status`` with the last 14 days of them."""

from __future__ import annotations

import datetime
import json
from typing import Any

from m2b import cockpit_counts
from m2b.radar import sweep_chain
from test_cockpit_go import CockpitGoTest
from test_radar_pulls import RadarPullsTest
from test_runner import RunnerTest


def _events(test: Any) -> list[dict[str, Any]]:
    folder = cockpit_counts.events_folder(test.machine)
    if not folder.is_dir():
        return []
    return [json.loads(path.read_text(encoding="utf-8")) for path in sorted(folder.iterdir())]


class TabOpenedTest(RadarPullsTest):
    def test_the_first_read_of_an_opened_tab_counts_it_once(self) -> None:
        """Covers: B395"""
        self.run_json("radar", "--today", "2026-11-30", "--day", "--opened")
        self.run_json("radar", "--today", "2026-11-30", "--day")

        events = _events(self)
        self.assertEqual([event["kind"] for event in events], ["opened"])
        self.assertIsNotNone(datetime.datetime.fromisoformat(events[0]["at"]).utcoffset())

    def test_a_read_of_one_topic_counts_nothing(self) -> None:
        """Covers: B395"""
        self.run_json("radar", "--today", "2026-11-30", "--day", "--topic", "Acme Ltd", "--opened")

        self.assertEqual(_events(self), [])


class JumpCountedTest(CockpitGoTest):
    def test_each_jump_counts_with_how_it_went_and_where_it_was_asked(self) -> None:
        """Covers: B395"""
        self.environ.pop("HERDR_PANE_ID")

        self.run_json("cockpit", "go", "--via", "tab")
        self.run_json("cockpit", "go", "--via", "command")
        self.run_json("cockpit", "go")

        self.assertEqual(
            [(event["kind"], event["state"], event["via"]) for event in _events(self)],
            [("go", "no_herdr", "tab"), ("go", "no_herdr", "command"), ("go", "no_herdr", "terminal")],
        )

    def test_a_state_folder_that_takes_no_file_costs_the_jump_nothing(self) -> None:
        """Covers: B395"""
        self.environ.pop("HERDR_PANE_ID")
        self.machine.state_dir.mkdir(parents=True, exist_ok=True)
        cockpit_counts.events_folder(self.machine).write_text("a file where the folder would be", encoding="utf-8")

        answer = self.run_json("cockpit", "go", "--via", "tab")

        self.assertEqual(answer["state"], "no_herdr")


class StatusCountsTest(RunnerTest):
    def setUp(self) -> None:
        super().setUp()
        self.curating()
        self.now = datetime.datetime.now().astimezone()

    def event(self, days_ago: int, kind: str, **fields: Any) -> None:
        at = self.now - datetime.timedelta(days=days_ago)
        cockpit_counts.write_event(self.machine, kind, at, **fields)

    def run_event(self, days_ago: int, number: int, **fields: Any) -> None:
        folder = sweep_chain.events_folder(self.machine)
        folder.mkdir(parents=True, exist_ok=True)
        at = self.now - datetime.timedelta(days=days_ago)
        payload = {
            "at": at.isoformat(timespec="seconds"),
            "seconds": 50.0,
            "outcome": "ok",
            "error": None,
            "turns": 9,
            "cost_usd": 0.5,
            "denials": [],
            "open_entries_before": 4,
            "open_entries_after": 6,
            **fields,
        }
        stamp = at.astimezone(datetime.timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
        (folder / f"{stamp}-run{number}.json").write_text(json.dumps(payload), encoding="utf-8")

    def test_status_counts_each_day_of_the_last_14_the_tab_opened_the_jumps_and_the_sweep_runs(self) -> None:
        """Covers: B396"""
        for _ in range(3):
            self.event(0, "opened")
        self.event(0, "go", state="focused", via="tab")
        self.event(0, "go", state="trust", via="command")
        self.run_event(0, 1)
        self.run_event(0, 2, outcome="failed", error="usage limit", seconds=12.5, open_entries_after=None)
        self.event(2, "opened")
        self.event(15, "opened")
        self.run_event(15, 1)
        # Older than the window and unreadable: not read at all, so not counted as unreadable either.
        old = cockpit_counts.events_folder(self.machine) / "20200101T000000000000Z-opened-0a1b2c3d.json"
        old.write_text("not json", encoding="utf-8")

        counts = self.run_json("status")["cockpit"]

        today = self.now.date()
        self.assertEqual(counts["days"], 14)
        self.assertEqual(
            counts["each"],
            [
                {
                    "day": today.isoformat(),
                    "opened": 3,
                    "jumps": 2,
                    "by_command": 1,
                    "in_the_way": 1,
                    "sweep_runs": 2,
                    "sweep_seconds": 62.5,
                    "sweep_failed": 1,
                    "entries": 2,
                },
                {
                    "day": (today - datetime.timedelta(days=2)).isoformat(),
                    "opened": 1,
                    "jumps": 0,
                    "by_command": 0,
                    "in_the_way": 0,
                    "sweep_runs": 0,
                    "sweep_seconds": 0.0,
                    "sweep_failed": 0,
                    "entries": 0,
                },
            ],
        )
        self.assertEqual(counts["unreadable"], 0)
        out = self.run_command("status")[1]
        self.assertIn("cockpit, last 14 days:\n", out)
        self.assertIn(
            f"  {today.isoformat()}: tab opened 3 times, 2 jumps (1 by /cockpit, 1 stood in the way),"
            " 2 sweep runs in 62 s (1 failed, open entries +2)\n",
            out,
        )
        self.assertIn(f"  {(today - datetime.timedelta(days=2)).isoformat()}: tab opened 1 time\n", out)

    def test_status_has_no_cockpit_line_while_nothing_was_counted_and_skips_a_file_it_cannot_read(self) -> None:
        """Covers: B396"""
        self.assertEqual(self.run_json("status")["cockpit"], {"days": 14, "each": [], "unreadable": 0})
        self.assertNotIn("cockpit, last", self.run_command("status")[1])

        folder = cockpit_counts.events_folder(self.machine)
        folder.mkdir(parents=True)
        (folder / "20261208T080000000000Z-opened.json").write_text("not json", encoding="utf-8")

        self.assertEqual(self.run_json("status")["cockpit"], {"days": 14, "each": [], "unreadable": 1})
        self.assertIn("cockpit, last 14 days: 1 event file could not be read\n", self.run_command("status")[1])
