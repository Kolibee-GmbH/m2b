"""The radar's view (``m2b radar``), its list of sources and the cursor of each source."""

from __future__ import annotations

import datetime
import json
from typing import Any

from m2b import cli
from test_radar_entries import AT, RadarCommandTest

SOURCES = """# Sources

## Mail (work)

Read the folder mail/ with Read and Glob; what you sent is under mail/sent/.
Noise: build notices, newsletters.

## Chat

Read chat/*.jsonl; your own messages carry "from": "me".

## Newsletter digest

Read digest/; nothing goes out from here.
Outgoing: none
"""
ASKED = "Can you decide on the export format by Friday?"


class RadarViewTest(RadarCommandTest):
    def setUp(self) -> None:
        super().setUp()
        (self.store_root / "radar" / "sources.md").write_text(SOURCES, encoding="utf-8")

    def view(self, *extra: str) -> dict[str, Any]:
        answer: dict[str, Any] = self.run_json("radar", "--today", "2026-11-30", *extra)
        return answer

    def checked(self, source: str, until: str, outgoing: str | None = None) -> tuple[int, str, str]:
        extra = ("--outgoing-until", outgoing) if outgoing is not None else ()
        return self.run_command("radar", "checked", source, "--until", until, *extra)

    def asked(self) -> str:
        entry_id: str = self.added(kind="ask", source="mail-work", quote=ASKED, topic="Acme Ltd")["id"]
        return entry_id


class AnsweredTest(RadarViewTest):
    def test_an_ask_is_yours_only_once_every_source_with_an_outgoing_side_was_read_past_it(self) -> None:
        """Covers: B332"""
        entry_id = self.asked()
        self.checked("mail-work", "2026-11-29T18:00:00+01:00", "2026-11-29T18:00:00+01:00")

        (topic,) = self.view()["topics"]
        (ask,) = topic["ask"]
        self.assertEqual((topic["topic"], ask["id"], ask["not_checked"]), ("Acme Ltd", entry_id, ["chat"]))
        code, out, _ = self.run_command("radar", "--today", "2026-11-30")
        self.assertIn("not checked whether you answered: chat", out)

        self.checked("chat", "2026-11-29T20:00:00+01:00", "2026-11-29T20:00:00+01:00")

        (topic,) = self.view()["topics"]
        self.assertEqual(topic["ask"][0]["not_checked"], [])
        code, out, _ = self.run_command("radar", "--today", "2026-11-30")
        self.assertEqual(code, cli.EXIT_OK)
        self.assertNotIn("not checked whether you answered", out)

    def test_an_outgoing_side_read_only_up_to_the_ask_has_not_seen_an_answer(self) -> None:
        """Covers: B332"""
        self.asked()
        self.checked("mail-work", "2026-11-29T18:00:00+01:00", AT)
        self.checked("chat", "2026-11-29T18:00:00+01:00", "2026-11-29T18:00:00+01:00")

        (topic,) = self.view()["topics"]
        self.assertEqual(topic["ask"][0]["not_checked"], ["mail-work"])

    def test_an_ask_the_owner_confirmed_counts_as_checked(self) -> None:
        """Covers: B332"""
        self.added("--confirmed", kind="ask", quote=None, text="Decide on the export format")

        (topic,) = self.view()["topics"]
        self.assertEqual(topic["ask"][0]["not_checked"], [])


class ViewTest(RadarViewTest):
    def test_the_view_has_three_lists_per_topic_and_the_entries_without_a_topic_last(self) -> None:
        """Covers: B332"""
        promise = self.added(kind="promise", who="Kim Lee", quote="Slides by Friday", topic="Acme Ltd")["id"]
        wait = self.added(topic="Acme Ltd")["id"]
        loose = self.added(kind="wait", who="Sam Ortiz", quote="The ladder comes back on Sunday")["id"]
        closed = self.added(kind="promise", who="Alex Moreau", quote="I'll call you")["id"]
        self.run_command("radar", "close", closed, "--outcome", "called")

        answer = self.view()

        self.assertEqual(
            [
                (topic["topic"], [e["id"] for e in topic["promise"]], [e["id"] for e in topic["wait"]])
                for topic in answer["topics"]
            ],
            [("Acme Ltd", [promise], [wait]), (None, [], [loose])],
        )
        code, out, _ = self.run_command("radar", "--today", "2026-11-30")
        self.assertEqual(code, cli.EXIT_OK)
        lines = out.splitlines()
        for heading in ("Acme Ltd", "  You promised", "  You wait on", "No topic"):
            self.assertIn(heading, lines)
        self.assertNotIn("  Waits on you", lines[: lines.index("No topic")])
        self.assertLess(lines.index("Acme Ltd"), lines.index("No topic"))

    def test_topic_narrows_the_view_to_one_topic(self) -> None:
        """Covers: B332"""
        self.added(topic="Acme Ltd")
        self.added(kind="wait", who="Sam Ortiz", quote="The ladder comes back on Sunday")

        answer = self.view("--topic", "acme ltd")

        self.assertEqual([topic["topic"] for topic in answer["topics"]], ["Acme Ltd"])

    def test_sources_not_read_are_named_with_why(self) -> None:
        """Covers: B333"""
        self.checked("mail-work", "2026-11-29T18:00:00+01:00", "2026-11-29T18:00:00+01:00")
        self.checked("newsletter-digest", "2026-11-20T08:00:00+01:00")

        answer = self.view()

        self.assertEqual(
            answer["not_read"],
            [
                {"source": "chat", "reason": "never checked"},
                {"source": "newsletter-digest", "reason": "not checked since 2026-11-20"},
            ],
        )
        _, out, _ = self.run_command("radar", "--today", "2026-11-30")
        self.assertIn("Sources not read: chat (never checked), newsletter-digest (not checked since 2026-11-20)", out)

    def test_the_radar_named_alone_shows_the_view_not_its_help(self) -> None:
        """Covers: B160, B332"""
        code, out, err = self.run_command("radar")

        self.assertEqual(code, cli.EXIT_OK, err)
        self.assertNotIn("usage:", out)
        self.assertIn("Nothing open on the radar.", out)

    def test_a_store_without_a_list_of_sources_says_not_set_up(self) -> None:
        """Covers: B333"""
        (self.store_root / "radar" / "sources.md").unlink()

        answer = self.view()

        self.assertEqual(answer["not_read"], [{"source": "sources", "reason": "not set up"}])
        _, out, _ = self.run_command("radar", "--today", "2026-11-30")
        self.assertIn("Nothing open on the radar.", out)
        self.assertIn("Sources not read: not set up (radar/sources.md names none)", out)


class SourcesTest(RadarViewTest):
    def test_sources_lists_each_heading_as_a_slug_with_its_text_its_outgoing_side_and_its_cursor(self) -> None:
        """Covers: B333"""
        self.checked("chat", "2026-11-29T18:00:00+01:00", "2026-11-29T17:00:00+01:00")

        answer = self.run_json("radar", "sources")

        self.assertEqual(
            [(s["slug"], s["name"], s["outgoing"], s["read_until"], s["outgoing_until"]) for s in answer["sources"]],
            [
                ("mail-work", "Mail (work)", True, None, None),
                ("chat", "Chat", True, "2026-11-29T18:00:00+01:00", "2026-11-29T17:00:00+01:00"),
                ("newsletter-digest", "Newsletter digest", False, None, None),
            ],
        )
        self.assertIn("what you sent is under mail/sent/", answer["sources"][0]["text"])
        self.assertEqual(answer["built_in"], ["session", "tasks", "github", "capture"])

    def test_a_heading_in_any_script_is_a_source_and_one_that_repeats_a_name_is_named(self) -> None:
        """Covers: B333"""
        (self.store_root / "radar" / "sources.md").write_text(
            SOURCES + "\n## \u0427\u0430\u0442\n\nRead telegram/.\n\n## Mail work\n\nThe same name again.\n",
            encoding="utf-8",
        )

        code, out, err = self.run_command("radar", "sources", "--json")

        self.assertEqual(code, cli.EXIT_OK, err)
        self.assertIn("\u0447\u0430\u0442", [source["slug"] for source in json.loads(out)["sources"]])
        self.assertIn("'Mail work'", err)
        self.assertEqual(len(err.splitlines()), 1, err)
        self.assertIn("'Mail work'", self.run_command("radar")[2])

    def test_built_in_sources_are_taken_while_the_list_cannot_be_read(self) -> None:
        """Covers: B333"""
        (self.store_root / "radar" / "sources.md").write_bytes(b"## Caf\xe9\n")

        self.assertTrue(self.added(source="session", quote="Read in a session")["added"])
        code, _, err = self.add(source="chat", quote="Read in chat")
        self.assertEqual(code, cli.EXIT_PROBLEM, err)
        self.assertIn("radar/sources.md", err)

    def test_a_conflict_copy_of_a_cursor_is_named_as_one_and_not_as_an_entry(self) -> None:
        """Covers: B333"""
        self.checked("chat", "2026-11-29T18:00:00+01:00")
        cursor = self.store_root / "radar" / "checked" / "chat.json"
        (cursor.parent / "chat (Alex's conflicted copy 2026-11-29).json").write_bytes(cursor.read_bytes())

        _, _, err = self.run_command("radar")

        self.assertIn("conflict copy of radar/checked/chat.json; keep what holds in that file", err)
        self.assertNotIn("entry", err)
        self.assertEqual(len(err.splitlines()), 1, err)

    def test_now_moves_a_cursor_to_the_time_of_the_reading(self) -> None:
        """Covers: B333"""
        before = datetime.datetime.now(datetime.timezone.utc).replace(microsecond=0)

        code, _, err = self.checked("chat", "now", "now")

        self.assertEqual(code, cli.EXIT_OK, err)
        (source,) = [one for one in self.run_json("radar", "sources")["sources"] if one["slug"] == "chat"]
        for key in ("read_until", "outgoing_until"):
            moved = datetime.datetime.fromisoformat(source[key])
            self.assertIsNotNone(moved.utcoffset())
            self.assertGreaterEqual(moved, before)

    def test_one_call_moves_several_sources_and_shows_the_radar_after(self) -> None:
        """Covers: B333"""
        code, out, err = self.run_command("radar", "checked", "mail-work", "chat", "--until", "now", "--show")

        self.assertEqual(code, cli.EXIT_OK, err)
        read = {one["slug"]: one["read_until"] for one in self.run_json("radar", "sources")["sources"]}
        self.assertIsNotNone(read["mail-work"])
        self.assertEqual(read["chat"], read["mail-work"])
        self.assertIn("Sources not read: newsletter-digest (never checked)\n", out)

    def test_a_cursor_that_cannot_be_read_among_several_moves_none_of_them(self) -> None:
        """Covers: B333"""
        (self.store_root / "radar" / "checked").mkdir()
        (self.store_root / "radar" / "checked" / "chat.json").write_text("not json", encoding="utf-8")

        code, _, err = self.run_command("radar", "checked", "mail-work", "chat", "--until", "now")

        self.assertEqual(code, cli.EXIT_PROBLEM, err)
        self.assertFalse((self.store_root / "radar" / "checked" / "mail-work.json").exists())

    def test_a_source_the_list_lacks_among_several_moves_none_of_them(self) -> None:
        """Covers: B333"""
        code, _, err = self.run_command("radar", "checked", "chat", "phone", "--until", "2026-11-30T09:00:00+01:00")

        self.assertEqual(code, cli.EXIT_USAGE, err)
        self.assertIn("phone", err)
        self.assertFalse((self.store_root / "radar" / "checked").exists())

    def test_a_sweep_starts_from_the_time_the_sources_and_the_waits_in_one_answer(self) -> None:
        """Covers: B341"""
        self.checked("chat", "2026-11-29T18:00:00+01:00")
        wait = self.added(quote="by the 3rd", at="2026-11-20T09:00:00+01:00")["id"]
        before = datetime.datetime.now(datetime.timezone.utc).replace(microsecond=0)

        code, out, err = self.run_command("radar", "sweep")
        self.assertEqual(code, cli.EXIT_OK, err)
        start = json.loads(out)

        self.assertGreaterEqual(datetime.datetime.fromisoformat(start["now"]), before)
        chat = [one for one in start["sources"] if one["slug"] == "chat"]
        self.assertEqual(chat[0]["read_until"], "2026-11-29T18:00:00+01:00")
        self.assertEqual(start["not_set_up"], False)
        self.assertEqual([entry["id"] for entry in start["due"]], [wait])

    def test_a_list_without_headings_is_not_set_up_for_both_commands(self) -> None:
        """Covers: B333"""
        (self.store_root / "radar" / "sources.md").write_text("# Sources\n\nNothing yet.\n", encoding="utf-8")

        self.assertTrue(self.run_json("radar", "sources")["not_set_up"])
        self.assertEqual(self.view()["not_read"], [{"source": "sources", "reason": "not set up"}])

    def test_the_sources_name_the_file_to_write_whether_it_is_there_or_not(self) -> None:
        """Covers: B333"""
        file = str(self.store_root / "radar" / "sources.md")

        self.assertEqual(self.run_json("radar", "sources")["file"], file)
        (self.store_root / "radar" / "sources.md").unlink()
        self.assertEqual(self.run_json("radar", "sources")["file"], file)

    def test_a_cursor_moves_forward_never_back(self) -> None:
        """Covers: B333"""
        self.checked("chat", "2026-11-29T18:00:00+01:00", "2026-11-29T18:00:00+01:00")

        code, _, err = self.checked("chat", "2026-11-28T09:00:00+01:00", "2026-11-30T09:00:00+01:00")

        self.assertEqual(code, cli.EXIT_OK, err)
        self.assertIn("stays", err)
        (chat,) = [s for s in self.run_json("radar", "sources")["sources"] if s["slug"] == "chat"]
        self.assertEqual(
            (chat["read_until"], chat["outgoing_until"]), ("2026-11-29T18:00:00+01:00", "2026-11-30T09:00:00+01:00")
        )

    def test_a_cursor_file_with_a_time_without_offset_is_named_not_a_crash(self) -> None:
        """Covers: B333"""
        self.asked()
        (self.store_root / "radar" / "checked").mkdir()
        (self.store_root / "radar" / "checked" / "chat.json").write_text(
            '{"read_until": "2026-11-29T18:00:00", "outgoing_until": null}\n', encoding="utf-8"
        )

        for arguments in (("radar",), ("radar", "sources")):
            with self.subTest(arguments=arguments):
                code, out, err = self.run_command(*arguments)
                self.assertEqual((code, out), (cli.EXIT_PROBLEM, ""), err)
                self.assertIn("radar/checked/chat.json", err)
                self.assertNotIn("Traceback", err)

    def test_a_cursor_of_a_source_the_list_does_not_name_or_without_offset_is_refused(self) -> None:
        """Covers: B333"""
        for arguments in (("slack", "2026-11-29T18:00:00+01:00"), ("chat", "2026-11-29 18:00")):
            with self.subTest(arguments=arguments):
                code, _, err = self.checked(*arguments)
                self.assertEqual(code, cli.EXIT_USAGE, err)
        self.assertFalse((self.store_root / "radar" / "checked").exists())

    def test_an_entry_names_a_source_of_the_list_or_a_built_in_one(self) -> None:
        """Covers: B333"""
        code, _, err = self.add(source="slack")

        self.assertEqual(code, cli.EXIT_USAGE, err)
        self.assertIn("mail-work", err)
        for source in ("chat", "session", "github"):
            with self.subTest(source=source):
                self.assertTrue(
                    self.added(source=source, who=f"Someone at {source}", quote=f"Read in {source}")["added"]
                )
