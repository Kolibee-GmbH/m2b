"""How a sweep run says what it left: ``m2b radar checked --more`` and ``--failed``."""

from __future__ import annotations

import json
from typing import Any

from m2b import cli
from test_radar_entries import RadarCommandTest

SOURCES = "# Sources\n\n## Mail\n\nRead the folder mail/.\n\n## Chat\n\nRead chat/.\n"
AT = "2026-12-07T10:00:00+01:00"
LATER = "2026-12-07T12:00:00+01:00"


class CheckedMoreTest(RadarCommandTest):
    """Covers: B360"""

    def setUp(self) -> None:
        super().setUp()
        (self.store_root / "radar" / "sources.md").write_text(SOURCES, encoding="utf-8")

    def cursor(self, slug: str) -> dict[str, Any]:
        found: dict[str, Any] = json.loads(
            (self.store_root / "radar" / "checked" / f"{slug}.json").read_text(encoding="utf-8")
        )
        return found

    def test_more_keeps_how_many_items_wait_beside_the_cursor(self) -> None:
        code, _, err = self.run_command("radar", "checked", "mail", "--until", AT, "--more", "12")
        self.assertEqual(cli.EXIT_OK, code, err)
        self.assertEqual((AT, 12), (self.cursor("mail")["read_until"], self.cursor("mail")["more"]))

    def test_a_reading_without_more_says_nothing_waits(self) -> None:
        self.run_command("radar", "checked", "mail", "--until", AT, "--more", "12")
        self.run_command("radar", "checked", "mail", "--until", LATER)
        self.assertEqual(0, self.cursor("mail")["more"])

    def test_more_is_a_count(self) -> None:
        code, _, _ = self.run_command("radar", "checked", "mail", "--until", AT, "--more", "-1")
        self.assertEqual(cli.EXIT_USAGE, code)

    def test_a_source_that_failed_keeps_its_times_and_says_why(self) -> None:
        self.run_command("radar", "checked", "mail", "--until", AT)
        code, _, err = self.run_command("radar", "checked", "mail", "--failed", "the connector is signed out")
        self.assertEqual(cli.EXIT_OK, code, err)
        cursor = self.cursor("mail")
        self.assertEqual((AT, "the connector is signed out"), (cursor["read_until"], cursor["failed"]))

    def test_a_later_reading_clears_the_failure(self) -> None:
        self.run_command("radar", "checked", "chat", "--failed", "the connector is signed out")
        self.run_command("radar", "checked", "chat", "--until", LATER)
        self.assertIsNone(self.cursor("chat")["failed"])

    def test_failed_goes_alone_and_until_is_needed_without_it(self) -> None:
        both = self.run_command("radar", "checked", "mail", "--until", AT, "--failed", "x")
        neither = self.run_command("radar", "checked", "mail")
        self.assertEqual((cli.EXIT_USAGE, cli.EXIT_USAGE), (both[0], neither[0]))

    def test_a_failure_keeps_one_line(self) -> None:
        self.run_command("radar", "checked", "mail", "--failed", "first line\nsecond line")
        self.assertEqual("first line second line", self.cursor("mail")["failed"])

    def test_failed_with_a_name_the_list_lacks_writes_no_source(self) -> None:
        code, _, _ = self.run_command("radar", "checked", "mail", "typo", "--failed", "x")
        self.assertEqual(cli.EXIT_USAGE, code)
        self.assertFalse((self.store_root / "radar" / "checked" / "mail.json").exists())
