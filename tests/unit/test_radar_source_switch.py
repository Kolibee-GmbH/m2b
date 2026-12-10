"""Each source of ``radar/sources.md`` on its own switch: in the settings, and written as the line ``Off: yes``."""

from __future__ import annotations

import unittest
from typing import Any

from m2b import cli
from m2b.config import catalog
from m2b.radar import sweep_run
from m2b.radar.sources import SOURCES_FILE, turned
from test_radar_entries import RadarCommandTest

SOURCES = (
    "# Sources\n\n## Mail\n\nRead the folder mail/.\nTools: mcp__acme_mail__list_messages\n\n"
    "## Chat\n\nRead chat/.\noff: YES\nTools: mcp__acme_chat__get_thread\nOff: yes\n"
)
WITH_MAIL_OFF = (
    "# Sources\n\n## Mail\nOff: yes\n\nRead the folder mail/.\nTools: mcp__acme_mail__list_messages\n\n"
    "## Chat\n\nRead chat/.\noff: YES\nTools: mcp__acme_chat__get_thread\nOff: yes\n"
)
WITH_CHAT_ON = (
    "# Sources\n\n## Mail\n\nRead the folder mail/.\nTools: mcp__acme_mail__list_messages\n\n"
    "## Chat\n\nRead chat/.\nTools: mcp__acme_chat__get_thread\n"
)
GROUP = "radar-sources"
BUILT_IN_SWITCHES = ["radar.github", "radar.sessions", "radar.bitbucket"]


class TurnedTest(unittest.TestCase):
    def test_off_writes_the_line_below_the_heading_and_changes_nothing_else(self) -> None:
        """Covers: B372"""
        self.assertEqual(turned(SOURCES, "mail", on=False), WITH_MAIL_OFF)

    def test_on_removes_every_line_of_that_source_alone(self) -> None:
        """Covers: B372"""
        self.assertEqual(turned(SOURCES, "chat", on=True), WITH_CHAT_ON)
        self.assertEqual(turned(WITH_MAIL_OFF, "mail", on=True), SOURCES)

    def test_a_source_already_so_is_left_as_it_is(self) -> None:
        """Covers: B372"""
        self.assertEqual(turned(SOURCES, "mail", on=True), SOURCES)
        self.assertEqual(turned(SOURCES, "chat", on=False), SOURCES)

    def test_a_name_the_list_does_not_have_is_none(self) -> None:
        """Covers: B372"""
        self.assertIsNone(turned(SOURCES, "forum", on=False))
        self.assertIsNone(turned("## ---\nRead notes/.\n", "", on=False))

    def test_the_heading_that_is_the_source_is_turned_and_a_later_one_of_the_same_name_is_not(self) -> None:
        """Covers: B372"""
        text = "## Mail\r\nRead mail/.\r\n# Notes\r\nOff: yes\r\n## mail\r\nOff: yes\r\n"

        self.assertEqual(
            turned(text, "mail", on=False),
            "## Mail\r\nOff: yes\r\nRead mail/.\r\n# Notes\r\nOff: yes\r\n## mail\r\nOff: yes\r\n",
        )


class SwitchCommandTest(RadarCommandTest):
    def setUp(self) -> None:
        super().setUp()
        self.sources = self.store_root / "radar" / "sources.md"
        self.sources.write_text(SOURCES, encoding="utf-8")

    def source_off(self, slug: str) -> bool:
        answer: dict[str, Any] = self.run_json("radar", "--today", "2026-12-07")
        (found,) = [source for source in answer["sources"] if source["slug"] == slug]
        off: bool = found["off"]
        return off

    def test_settings_set_turns_a_source_off_and_on(self) -> None:
        """Covers: B372"""
        code, out, err = self.run_command("settings", "set", "radar.sources.mail", "false")
        self.assertEqual((code, out, err), (cli.EXIT_OK, "", ""))
        self.assertEqual(self.sources.read_text(encoding="utf-8"), WITH_MAIL_OFF)
        self.assertTrue(self.source_off("mail"))

        self.run_command("settings", "set", "radar.sources.mail", "true")
        self.assertEqual(self.sources.read_text(encoding="utf-8"), SOURCES)
        self.assertFalse(self.source_off("mail"))

    def test_a_sessions_shell_turns_a_source_either_way(self) -> None:
        """Covers: B372"""
        self.environ["CLAUDECODE"] = "1"

        code, _, err = self.run_command("settings", "set", "radar.sources.chat", "true")

        self.assertEqual(code, cli.EXIT_OK, err)
        self.assertEqual(self.sources.read_text(encoding="utf-8"), WITH_CHAT_ON)

    def test_a_sweep_run_turns_no_source(self) -> None:
        """Covers: B372"""
        self.environ[sweep_run.SWEEP_RUN_VARIABLE] = "1"

        code, out, err = self.run_command("settings", "set", "radar.sources.mail", "false")

        self.assertEqual((code, out), (cli.EXIT_USAGE, ""))
        self.assertIn("refused in a sweep run", err)
        self.assertEqual(self.sources.read_text(encoding="utf-8"), SOURCES)

    def test_a_source_the_list_does_not_name_or_a_value_that_is_no_switch_is_refused(self) -> None:
        """Covers: B372"""
        code, _, err = self.run_command("settings", "set", "radar.sources.forum", "false")
        self.assertEqual(code, cli.EXIT_USAGE)
        self.assertEqual(err, f"m2b: {SOURCES_FILE} names no source 'forum'; it names mail, chat\n")

        code, _, err = self.run_command("settings", "set", "radar.sources.mail", "off")
        self.assertEqual(code, cli.EXIT_USAGE)
        self.assertEqual(err, "m2b: radar.sources.mail is true or false, not off\n")
        self.assertEqual(self.sources.read_text(encoding="utf-8"), SOURCES)

    def test_without_a_list_no_source_is_turned(self) -> None:
        """Covers: B372"""
        self.sources.unlink()

        code, _, err = self.run_command("settings", "set", "radar.sources.mail", "false")

        self.assertEqual(code, cli.EXIT_USAGE)
        self.assertEqual(err, f"m2b: {SOURCES_FILE} names no source 'mail'; it names none\n")
        self.assertFalse(self.sources.exists())


class SourcesInTheSettingsTest(SwitchCommandTest):
    def listed(self) -> dict[str, Any]:
        answer: dict[str, Any] = self.run_json("settings")
        return answer

    def in_group(self) -> list[dict[str, Any]]:
        held = [entry for entry in self.listed()["settings"] if entry["group"] == GROUP]
        return sorted(held, key=lambda entry: entry["place"])

    def test_the_group_holds_the_pull_requests_the_sessions_and_every_source_with_its_switch(self) -> None:
        """Covers: B373"""
        answer = self.listed()

        self.assertIn({"name": GROUP, "title": "Radar sources", "folded": False}, answer["groups"])
        names = [group["name"] for group in answer["groups"]]
        self.assertEqual(names.index(GROUP), names.index("reads") + 1)
        held = self.in_group()
        self.assertEqual(
            [(entry["key"], entry["place"]) for entry in held],
            [
                ("radar.github", 1),
                ("radar.sessions", 2),
                ("radar.bitbucket", 3),
                ("radar.sources.mail", 4),
                ("radar.sources.chat", 5),
            ],
        )
        mail, chat = held[3:]
        self.assertEqual(
            (mail["scope"], mail["file"], mail["kind"], mail["title"], mail["choices"], mail["default"]),
            (catalog.STORE, SOURCES_FILE, catalog.SWITCH, "Mail", [True, False], True),
        )
        self.assertEqual((mail["value"], mail["shows"], chat["value"], chat["shows"]), (True, "on", False, "off"))
        self.assertEqual(mail["change"], "m2b settings set radar.sources.mail true|false")
        self.assertEqual((mail["changed_by"], mail["read"], mail["curation"]), (catalog.COMMAND, True, False))

    def test_a_source_refused_for_its_tools_says_why_it_is_not_read(self) -> None:
        """Covers: B373"""
        self.sources.write_text("## Mail\nTools: mcp__acme_mail__send_message\n", encoding="utf-8")

        (mail,) = self.in_group()[3:]

        self.assertEqual(mail["value"], True)
        self.assertIn("send", mail["does"])

    def test_a_name_from_another_device_is_written_out(self) -> None:
        """Covers: B373"""
        self.sources.write_text("## Ma​il\n", encoding="utf-8")

        (mail,) = self.in_group()[3:]

        self.assertEqual(mail["title"], "Ma<U+200B>il")

    def test_without_a_list_the_group_holds_the_three_built_in_switches(self) -> None:
        """Covers: B373"""
        self.sources.unlink()

        self.assertEqual([entry["key"] for entry in self.in_group()], BUILT_IN_SWITCHES)
        self.assertNotIn(SOURCES_FILE, self.listed()["not_read"])

    def test_a_list_that_cannot_be_read_is_named_among_the_files_not_read(self) -> None:
        """Covers: B373"""
        self.sources.write_bytes(b"## Mail\n\xff\n")

        answer = self.listed()

        self.assertIn("could not be read", answer["not_read"][SOURCES_FILE])
        self.assertEqual([entry["key"] for entry in self.in_group()], BUILT_IN_SWITCHES)

    def test_the_list_as_text_names_each_source_under_the_file(self) -> None:
        """Covers: B373"""
        code, out, _ = self.run_command("settings")

        self.assertEqual(code, cli.EXIT_OK)
        self.assertIn(f"\n\nRadar sources ({SOURCES_FILE})\n  radar.sources.mail: on\n", out)
        self.assertIn("\n  radar.sources.chat: off (default on)\n", out)
