"""Where each source stands: its time and the windows it could not read, and each source on or off."""

from __future__ import annotations

import json
from typing import Any

from m2b import cli
from m2b.config import machine
from m2b.radar import sweep_chain, sweep_run
from m2b.radar.sources import Sources
from test_radar_entries import RadarCommandTest

SOURCES = (
    "# Sources\n\n## Mail\n\nRead the folder mail/.\nTools: mcp__acme_mail__list_messages\n\n"
    "## Chat\n\nRead chat/.\nOff: yes\nTools: mcp__acme_chat__get_thread\n"
)
READ = "2026-12-07T14:00:00+01:00"
FROM, UNTIL = "2026-12-07T09:00:00+01:00", "2026-12-07T11:00:00+01:00"
OTHER_FROM, OTHER_UNTIL = "2026-12-06T09:00:00+01:00", "2026-12-06T11:00:00+01:00"
WHY = "the chat search returned 8 of 79 messages"


class SourceStateTest(RadarCommandTest):
    def setUp(self) -> None:
        super().setUp()
        (self.store_root / "radar" / "sources.md").write_text(SOURCES, encoding="utf-8")

    def view(self) -> dict[str, Any]:
        answer: dict[str, Any] = self.run_json("radar", "--today", "2026-12-07")
        return answer

    def source(self, slug: str) -> dict[str, Any]:
        (found,) = [source for source in self.view()["sources"] if source["slug"] == slug]
        return found

    def gap(self, *window: str, reason: str = WHY) -> tuple[int, str, str]:
        return self.run_command("radar", "checked", "mail", "--gap", *window, "--reason", reason)


class TimesAndGapsTest(SourceStateTest):
    def test_every_source_is_named_with_its_time(self) -> None:
        """Covers: B369"""
        self.run_command("radar", "checked", "mail", "--until", READ)

        mail, chat = self.view()["sources"]

        self.assertEqual((mail["slug"], mail["read_until"], mail["gaps"]), ("mail", READ, []))
        self.assertEqual((chat["slug"], chat["read_until"], chat["off"]), ("chat", None, True))
        _, out, _ = self.run_command("radar", "--today", "2026-12-07")
        self.assertIn("mail: read until 2026-12-07 14:00", out)

    def test_a_gap_stands_beside_the_cursor_until_that_window_is_done(self) -> None:
        """Covers: B369"""
        self.run_command("radar", "checked", "mail", "--until", READ)
        code, _, err = self.gap(FROM, UNTIL)
        self.assertEqual(cli.EXIT_OK, code, err)

        self.run_command("radar", "checked", "mail", "--until", "2026-12-07T18:00:00+01:00")
        code, _, err = self.run_command("radar", "checked", "mail", "--gap-done", OTHER_FROM, OTHER_UNTIL)
        self.assertEqual(cli.EXIT_USAGE, code)
        self.assertIn("has no gap", err)

        self.assertEqual(self.source("mail")["gaps"], [{"from": FROM, "until": UNTIL, "reason": WHY}])
        _, out, _ = self.run_command("radar", "--today", "2026-12-07")
        self.assertIn(f"not read from 2026-12-07 09:00 to 2026-12-07 11:00: {WHY}", out)

        code, _, err = self.run_command("radar", "checked", "mail", "--gap-done", FROM, UNTIL)
        self.assertEqual(cli.EXIT_OK, code, err)
        self.assertEqual(self.source("mail")["gaps"], [])

    def test_a_sweep_starts_from_the_open_windows_of_each_source(self) -> None:
        """Covers: B369"""
        self.gap(FROM, UNTIL)
        code, out, err = self.run_command("radar", "sweep")
        self.assertEqual(cli.EXIT_OK, code, err)
        (mail,) = [source for source in json.loads(out)["sources"] if source["slug"] == "mail"]
        self.assertEqual(mail["gaps"], [{"from": FROM, "until": UNTIL, "reason": WHY}])
        code, _, err = self.run_command("radar", "checked", "mail", "--gap-done", "yesterday", UNTIL)
        self.assertEqual(cli.EXIT_USAGE, code)
        self.assertIn("--gap-done", err)

    def test_a_source_read_whole_shows_no_gap(self) -> None:
        """Covers: B369"""
        self.run_command("radar", "checked", "mail", "--until", READ)
        _, out, _ = self.run_command("radar", "--today", "2026-12-07")
        self.assertNotIn("not read from", out)

    def test_a_gap_is_a_window_with_its_reason_of_a_listed_source(self) -> None:
        """Covers: B369"""
        for window, reason, problem in (
            ((UNTIL, FROM), WHY, "before"),
            ((FROM, UNTIL), "", "--reason"),
            (("2026-12-07T09:00:00", UNTIL), WHY, "offset"),
        ):
            with self.subTest(window=window, reason=reason):
                code, _, err = self.gap(*window, reason=reason)
                self.assertEqual(cli.EXIT_USAGE, code)
                self.assertIn(problem, err)
        code, _, err = self.run_command("radar", "checked", "wiki", "--gap", FROM, UNTIL, "--reason", WHY)
        self.assertEqual(cli.EXIT_USAGE, code)
        code, _, err = self.run_command(
            "radar", "checked", "mail", "--gap", FROM, UNTIL, "--reason", WHY, "--until", READ
        )
        self.assertEqual(cli.EXIT_USAGE, code)
        self.assertIn("alone", err)

    def test_a_reading_and_a_failure_keep_the_gaps(self) -> None:
        """Covers: B369"""
        self.gap(FROM, UNTIL)
        self.run_command("radar", "checked", "mail", "--until", READ, "--more", "3")
        self.run_command("radar", "checked", "mail", "--failed", "signed out")
        self.assertEqual(len(Sources(self.store).cursor("mail").gaps), 1)


class TurnedOffTest(SourceStateTest):
    def test_a_source_turned_off_is_not_read_and_named_turned_off(self) -> None:
        """Covers: B370"""
        answer = self.view()
        self.assertIn({"source": "chat", "reason": "turned off"}, answer["not_read"])
        code, out, err = self.run_command("radar", "sweep")
        self.assertEqual(cli.EXIT_OK, code, err)
        sweep = json.loads(out)
        (chat,) = [source for source in sweep["sources"] if source["slug"] == "chat"]
        self.assertEqual(chat["refused"], "turned off")
        self.assertIn("Read chat/.", chat["text"])
        (listed,) = [source for source in Sources(self.store).listed() or [] if source.slug == "chat"]
        command = sweep_run.sweep_command("claude", sweep_run.plugin_root(), [listed], "sonnet", 1, None)
        self.assertNotIn("mcp__acme_chat__get_thread", command)

    def test_an_ask_waits_on_no_source_turned_off(self) -> None:
        """Covers: B370"""
        code, _, err = self.add(kind="ask", source="mail")
        self.assertEqual(cli.EXIT_OK, code, err)
        (ask,) = [one for topic in self.view()["topics"] for one in topic["ask"]]
        self.assertEqual(ask["not_checked"], ["mail"])

    def test_the_chain_names_a_source_turned_off_as_such(self) -> None:
        """Covers: B370"""
        end = sweep_chain.run_chain(
            self.store,
            self.machine,
            {"CLAUDE_CONFIG_DIR": str(self.home.parent / "claude-config")},
            "claude",
            lambda *_: sweep_run.SweepRun("not reached", 0.0, None, None, ()),
            lambda: 0.0,
            lambda: __import__("datetime").datetime(2026, 12, 7, 9, 0).astimezone(),
        )
        self.assertEqual(end.stopped["chat"], "it is turned off")
        self.assertEqual(
            json.loads(sweep_chain.progress_file(self.machine).read_text())["sources"]["chat"]["stopped"],
            "it is turned off",
        )


class SessionsSwitchTest(SourceStateTest):
    def test_radar_sessions_off_asks_claude_code_nothing_and_names_sessions_turned_off(self) -> None:
        """Covers: B371"""
        machine.set_machine_config_value(self.machine, "radar.sessions", False)
        sessions = self.machine.state_dir / "sessions"
        sessions.mkdir(parents=True)
        record = {
            "session": "0f6a3c1e-5b7d-4e2a-9c48-1d2e3f4a5b6c",
            "folder": "/x",
            "status": "waiting",
            "since": "2026-12-07T08:00:00Z",
        }
        (sessions / f"{record['session']}.json").write_text(json.dumps(record), encoding="utf-8")

        answer = self.view()

        self.assertIn({"source": "sessions", "reason": "turned off"}, answer["not_read"])
        self.assertEqual([s for topic in answer["topics"] for s in topic["sessions"]], [])
        self.assertTrue((sessions / f"{record['session']}.json").exists())
