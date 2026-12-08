"""What the Cockpit reads besides the radar: the last answer of ``m2b radar --json --day``, kept in the
machine's state folder for the tab's first lines, and how the sweep on this machine stands."""

from __future__ import annotations

import datetime
import json
import os
import stat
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
