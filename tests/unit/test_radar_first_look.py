"""Where a sweep starts reading a source: from its cursor, or 30 days back for one never read."""

from __future__ import annotations

import datetime
import json
from typing import Any

from m2b import cli
from m2b.radar.sources import FIRST_LOOK_DAYS
from test_radar_entries import RadarCommandTest

SOURCES = "## Mail\n\nRead the folder mail/.\n\n## Chat\n\nRead chat/.\nOutgoing: none\n"


class FirstLookTest(RadarCommandTest):
    def setUp(self) -> None:
        super().setUp()
        (self.store_root / "radar" / "sources.md").write_text(SOURCES, encoding="utf-8")

    def by_slug(self, command: str) -> dict[str, dict[str, Any]]:
        """The sources as ``m2b radar sweep`` answers them, always JSON, or ``m2b radar sources --json``."""
        if command == "sweep":
            code, out, err = self.run_command("radar", "sweep")
            self.assertEqual(code, cli.EXIT_OK, err)
            answer: dict[str, Any] = json.loads(out)
        else:
            answer = self.run_json("radar", command)
        return {source["slug"]: source for source in answer["sources"]}

    def test_a_source_never_read_starts_thirty_days_back(self) -> None:
        """Covers: B378"""
        before = datetime.datetime.now().astimezone()

        for command in ("sweep", "sources"):
            with self.subTest(command=command):
                chat = self.by_slug(command)["chat"]
                read_from = datetime.datetime.fromisoformat(chat["read_from"])
                back = before - read_from
                self.assertEqual(FIRST_LOOK_DAYS, 30)
                self.assertLess(abs(back - datetime.timedelta(days=30)), datetime.timedelta(minutes=1))
                self.assertIsNone(chat["read_until"])
                self.assertEqual(chat["outgoing_from"], chat["read_from"])

    def test_a_source_read_before_starts_at_its_cursor_and_its_own_messages_at_theirs(self) -> None:
        """Covers: B378"""
        now = datetime.datetime.now().astimezone().replace(microsecond=0)
        read, outgoing = now - datetime.timedelta(days=10), now - datetime.timedelta(days=11)
        self.run_command(
            "radar", "checked", "mail", "--until", read.isoformat(), "--outgoing-until", outgoing.isoformat()
        )
        self.run_command("radar", "checked", "chat", "--until", read.isoformat())

        sources = self.by_slug("sweep")
        mail, chat = sources["mail"], sources["chat"]

        self.assertEqual((mail["read_from"], mail["outgoing_from"]), (read.isoformat(), outgoing.isoformat()))
        self.assertEqual(chat["read_from"], read.isoformat())
        # Its own messages were never read: from a month back, so an answer before the cursor still counts.
        back = now - datetime.datetime.fromisoformat(chat["outgoing_from"])
        self.assertLess(abs(back - datetime.timedelta(days=FIRST_LOOK_DAYS)), datetime.timedelta(minutes=1))

    def test_the_owners_messages_start_no_later_than_the_source_after_a_long_rest(self) -> None:
        """Covers: B378"""
        rested = (datetime.datetime.now().astimezone() - datetime.timedelta(days=40)).replace(microsecond=0)
        self.run_command("radar", "checked", "chat", "--until", rested.isoformat())

        chat = self.by_slug("sweep")["chat"]

        self.assertEqual(chat["read_from"], rested.isoformat())
        self.assertEqual(chat["outgoing_from"], rested.isoformat())
