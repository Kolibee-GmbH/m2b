"""The sessions that wait on the owner, in ``m2b radar``: the band's files against ``claude agents --json``."""

from __future__ import annotations

import datetime
import json
from typing import Any

from m2b import cli
from m2b.radar import sweep_run
from test_radar_view import RadarViewTest

WAITING = "0f6a3c1e-5b7d-4e2a-9c48-1d2e3f4a5b6c"
ASKING = "1a2b3c4d-0000-4e2a-9c48-1d2e3f4a5b6c"
WORKING = "2b3c4d5e-0000-4e2a-9c48-1d2e3f4a5b6c"
GONE = "3c4d5e6f-0000-4e2a-9c48-1d2e3f4a5b6c"


class RadarSessionsTest(RadarViewTest):
    def setUp(self) -> None:
        super().setUp()
        self.agents = self.home.parent / "agents.json"
        self.agents.write_text(json.dumps({"agents": []}), encoding="utf-8")
        config = json.loads(self.machine.config_file.read_text(encoding="utf-8"))
        config["executables"]["claude"] = self.fake_program("claude", "fake_claude_agents.py", self.agents)
        self.machine.config_file.write_text(json.dumps(config), encoding="utf-8")
        self.now = datetime.datetime.now(datetime.timezone.utc).replace(microsecond=0)

    def session(self, session: str, status: str, minutes_ago: int, answer: str = "", **extra: Any) -> None:
        folder = self.machine.state_dir / "sessions"
        folder.mkdir(parents=True, exist_ok=True)
        since = (self.now - datetime.timedelta(minutes=minutes_ago)).isoformat().replace("+00:00", "Z")
        record = {
            "session": session,
            "folder": f"{self.environ['HOME']}/work/acme-export",
            "status": status,
            "since": since,
            "answer": answer,
            "endsInQuestion": answer.endswith("?"),
            **extra,
        }
        (folder / f"{session}.json").write_text(json.dumps(record), encoding="utf-8")

    def running(self, *sessions: str, fails: bool = False) -> None:
        agents = [{"sessionId": session, "kind": "interactive", "status": "busy"} for session in sessions]
        self.agents.write_text(json.dumps({"agents": agents, "fails": fails}), encoding="utf-8")

    def shown(self) -> list[dict[str, Any]]:
        return [session for topic in self.view()["topics"] for session in topic["sessions"]]


class WaitingSessionsTest(RadarSessionsTest):
    def test_a_session_that_waits_or_asked_is_listed_under_its_topic_with_how_long(self) -> None:
        """Covers: B335"""
        self.session(WAITING, "waiting", 125, waitingFor="permission prompt")
        self.session(ASKING, "idle", 15, answer="Shall I send Dana the export now?")
        self.session(WORKING, "busy", 3, answer="Reading the files?")
        self.running(WAITING, ASKING, WORKING)

        (topic,) = self.view()["topics"]

        self.assertEqual(topic["topic"], "Acme Ltd")
        self.assertEqual(
            [(s["session"], s["waiting_for"], s["minutes"]) for s in topic["sessions"]],
            [(WAITING, "permission prompt", 125), (ASKING, None, 15)],
        )
        self.assertEqual(topic["sessions"][1]["question"], "Shall I send Dana the export now?")
        _, out, _ = self.run_command("radar", "--today", "2026-11-30")
        self.assertIn("  Waits on you", out)
        self.assertIn("session 0f6a3c1e  acme-export: waits on a permission prompt, for 2 h", out)
        self.assertIn('session 1a2b3c4d  acme-export: asked, 15 min ago: "Shall I send Dana the export now?"', out)

    def test_a_session_claude_code_no_longer_lists_is_dropped_with_its_file(self) -> None:
        """Covers: B335"""
        self.session(WAITING, "waiting", 5, waitingFor="input needed")
        self.session(GONE, "waiting", 600, waitingFor="permission prompt")
        self.running(WAITING)

        self.assertEqual([s["session"] for s in self.shown()], [WAITING])
        self.assertFalse((self.machine.state_dir / "sessions" / f"{GONE}.json").exists())

    def test_where_claude_code_cannot_say_which_run_every_file_is_shown_and_that_is_said(self) -> None:
        """Covers: B335"""
        self.session(WAITING, "waiting", 5, waitingFor="input needed")
        self.session(GONE, "waiting", 600, waitingFor="permission prompt")
        self.running(fails=True)

        answer = self.view()

        self.assertEqual(sorted(s["session"] for t in answer["topics"] for s in t["sessions"]), sorted([WAITING, GONE]))
        self.assertIn({"source": "sessions", "reason": "could not check which still run"}, answer["not_read"])
        self.assertTrue((self.machine.state_dir / "sessions" / f"{GONE}.json").exists())

    def test_a_session_file_that_cannot_be_read_is_named_and_the_others_are_shown(self) -> None:
        """Covers: B335"""
        self.session(WAITING, "waiting", 5, waitingFor="input needed")
        (self.machine.state_dir / "sessions" / f"{ASKING}.json").write_text("{not json", encoding="utf-8")
        self.running(WAITING, ASKING)

        code, out, err = self.run_command("radar", "--today", "2026-11-30", "--json")

        self.assertEqual(code, cli.EXIT_OK, err)
        self.assertEqual([s["session"] for t in json.loads(out)["topics"] for s in t["sessions"]], [WAITING])
        self.assertIn(f"{ASKING}.json", err)

    def test_a_file_that_cannot_be_read_of_a_session_that_ended_is_removed(self) -> None:
        """Covers: B335"""
        (self.machine.state_dir / "sessions").mkdir(parents=True)
        (self.machine.state_dir / "sessions" / f"{GONE}.json").write_text('{"session": "', encoding="utf-8")
        self.running(WAITING)

        code, _, err = self.run_command("radar", "--today", "2026-11-30")

        self.assertEqual((code, err), (cli.EXIT_OK, ""))
        self.assertFalse((self.machine.state_dir / "sessions" / f"{GONE}.json").exists())

    def test_a_folder_that_names_no_topic_puts_the_session_under_no_topic_and_topic_narrows(self) -> None:
        """Covers: B335"""
        self.session(WAITING, "waiting", 5, waitingFor="input needed")
        self.session(ASKING, "idle", 5, answer="Done with the export.")
        record = self.machine.state_dir / "sessions" / f"{WAITING}.json"
        moved = json.loads(record.read_text(encoding="utf-8"))
        record.write_text(json.dumps({**moved, "folder": f"{self.environ['HOME']}/garden"}), encoding="utf-8")
        self.running(WAITING, ASKING)

        self.assertEqual(
            [(t["topic"], [s["session"] for s in t["sessions"]]) for t in self.view()["topics"]], [(None, [WAITING])]
        )
        self.assertEqual(self.view("--topic", "Acme Ltd")["topics"], [])
        _, out, _ = self.run_command("radar", "--today", "2026-11-30")
        self.assertIn("No topic", out)
        self.assertIn("session 0f6a3c1e  garden: needs your input, for 5 min", out)

    def test_without_session_files_claude_code_is_not_asked(self) -> None:
        """Covers: B335"""
        self.view()

        self.assertNotIn("calls", json.loads(self.agents.read_text(encoding="utf-8")))

    def test_a_sweep_runs_session_is_never_listed(self) -> None:
        """Covers: B363"""
        self.session(WAITING, "waiting", 5, waitingFor="input needed")
        self.session(ASKING, "idle", 1, answer="Shall I read the next 30 mails?")
        record = self.machine.state_dir / "sessions" / f"{ASKING}.json"
        moved = json.loads(record.read_text(encoding="utf-8"))
        sweeps = sweep_run.sweep_folder(self.machine)
        sweeps.mkdir(parents=True, exist_ok=True)
        record.write_text(json.dumps({**moved, "folder": str(sweeps)}), encoding="utf-8")

        self.running(WAITING, ASKING)
        self.assertEqual([s["session"] for s in self.shown()], [WAITING])
        self.running(fails=True)
        self.assertEqual([s["session"] for s in self.shown()], [WAITING])

    def test_the_file_of_a_sweep_run_that_ended_is_removed_as_any_other(self) -> None:
        """Covers: B363"""
        sweeps = sweep_run.sweep_folder(self.machine)
        sweeps.mkdir(parents=True, exist_ok=True)
        self.session(GONE, "busy", 1, folder=str(sweeps))
        self.running(WAITING)

        self.assertEqual(self.shown(), [])
        self.assertFalse((self.machine.state_dir / "sessions" / f"{GONE}.json").exists())


class PaneOfASessionTest(RadarSessionsTest):
    def test_the_herdr_pane_a_session_runs_in_comes_with_it_and_none_without_one(self) -> None:
        """Covers: B403"""
        self.session(WAITING, "waiting", 5, waitingFor="permission prompt", pane="w3:p2")
        self.session(ASKING, "idle", 15, answer="Shall I send Dana the export now?")
        self.running(WAITING, ASKING)

        panes = {session["session"]: session["pane"] for session in self.shown()}

        self.assertEqual(panes, {WAITING: "w3:p2", ASKING: None})
