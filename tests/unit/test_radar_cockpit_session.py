"""Before each prompt in the Cockpit folder: what changed on the radar since the session was last
given it, and the day as the tab read it last."""

from __future__ import annotations

import contextlib
import datetime
import io
import json
from typing import Any
from unittest import mock

from m2b import prompt_hook
from m2b.config import machine
from m2b.radar import cockpit, cockpit_session
from m2b.radar.entries import ASK, PROMISE, Radar
from m2b.radar.pending import Item, Pending, PendingError
from m2b.radar.sources import Sources, SourcesError
from m2b.store.guard import DatalessGuard
from test_hooks import ACME_BLOCK, SESSION, TOPICS
from test_radar_brief import add_to, entry
from test_radar_cockpit_start import FOUND, READ, CockpitStartFixture

SOURCES = "# Sources\n\n## Mail\n\nRead the folder mail/.\n"
NOW = datetime.datetime.now().astimezone()


class CockpitSessionFixture(CockpitStartFixture):
    def start(self, session_id: str = SESSION) -> str:
        code, out, err = self.hook("cockpit", {"session_id": session_id, "cwd": str(self.cockpit)})
        self.assertEqual((code, err), (0, ""))
        return out

    def added(self, text: str = "what is open?", folder: str | None = None, session_id: str = SESSION) -> str | None:
        hook_input = {"session_id": session_id, "cwd": folder or str(self.cockpit), "prompt": text}
        out = io.StringIO()
        guard = DatalessGuard(True, lstat=self.eviction.lstat)
        with (
            contextlib.redirect_stdout(out),
            mock.patch("m2b.store.factory.guard_for_platform", return_value=guard),
        ):
            code = prompt_hook.main(self.environ, io.StringIO(json.dumps(hook_input)))
        self.assertEqual(code, 0)
        if not out.getvalue():
            return None
        return str(json.loads(out.getvalue())["hookSpecificOutput"]["additionalContext"])

    def add(self, *entries: Any) -> list[str]:
        return add_to(self.store_root, self.home / "tmp", *entries)

    def keep_day(self, day: dict[str, Any], at: datetime.datetime = NOW) -> None:
        cockpit.keep(self.machine, {"topics": [], "day": day}, at)


def a_day(**parts: Any) -> dict[str, Any]:
    return {
        "date": NOW.date().isoformat(),
        "tasks": [],
        "tasks_not_read": None,
        "events": [],
        "events_not_read": None,
        "follow_ups": [],
        **parts,
    }


class ChangesTest(CockpitSessionFixture):
    def test_nothing_changed_adds_nothing(self) -> None:
        """Covers: B420"""
        self.add(entry(1))
        self.start()

        self.assertIsNone(self.added())

    def test_an_entry_that_came_is_added_once_under_the_data_header(self) -> None:
        """Covers: B420"""
        self.add(entry(1))
        self.start()
        (new,) = self.add(entry(2, PROMISE, who="Kim Lee", text="The slides", quotes=("I'll bring the slides",)))

        added = self.added()

        self.assertIsNotNone(added)
        assert added is not None
        self.assertTrue(added.startswith(cockpit_session.HEADER))
        self.assertIn(f"- new: {new} you promised Kim Lee: The slides (since 2026-11-30) · Acme Ltd\n", added)
        self.assertNotIn("I'll bring the slides", added)
        self.assertIsNone(self.added())

    def test_an_entry_closed_beside_the_chat_is_named_by_its_id(self) -> None:
        """Covers: B420"""
        (closed,) = self.add(entry(1))
        self.start()
        Radar(self.store()).close(closed, "done")

        self.assertIn(f"- no longer open: {closed}\n", self.added() or "")

    def test_an_ask_every_source_was_read_past_is_said_so(self) -> None:
        """Covers: B420"""
        self.write("radar/sources.md", SOURCES)
        (asked,) = self.add(entry(1, ASK, text="Decide on the export format"))
        self.start()
        Sources(self.store()).check("mail", NOW, outgoing_until=NOW)

        self.assertIn(f"- {asked}: every source was read past it", self.added() or "")

    def test_sources_that_cannot_be_read_at_a_prompt_leave_each_ask_as_noted(self) -> None:
        """Covers: B420"""
        self.write("radar/sources.md", SOURCES)
        (asked,) = self.add(entry(1, ASK, text="Decide on the export format"))
        self.start()
        self.add(entry(2, quotes=("Another message",)))
        with mock.patch("m2b.radar.cockpit_start.Sources.listed", side_effect=SourcesError("locked")):
            self.assertNotIn(asked, self.added() or "")
        Sources(self.store()).check("mail", NOW, outgoing_until=NOW)

        self.assertIn(f"- {asked}: every source was read past it", self.added() or "")

    def test_what_a_sweep_found_and_what_no_longer_waits_are_said(self) -> None:
        """Covers: B420"""
        pending = Pending(self.store())
        pending.hold(Item("0000000000a1", "mail", READ, "why", FOUND, PROMISE, "Kim Lee", "The budget sheet"))
        self.start()
        pending.hold(Item("0000000000a2", "mail", READ, "why", FOUND, PROMISE, "Dana Whitfield", "The test plan"))
        (self.store_root / "radar" / "pending" / "0000000000a1.json").unlink()

        added = self.added() or ""

        self.assertIn("- found by a sweep, waiting for the owner's yes: Dana Whitfield: The test plan\n", added)
        self.assertIn("- 1 found by a sweep no longer waits for the owner's yes\n", added)

    def test_an_entry_whose_file_cannot_be_read_now_is_not_said_to_be_closed(self) -> None:
        """Covers: B420"""
        _, evicted = self.add(entry(1), entry(2, quotes=("Another message",)))
        self.start()
        self.eviction.evicted.add(self.store_root / "radar" / f"{evicted}.md")
        (new,) = self.add(entry(3, quotes=("A third message",)))

        added = self.added() or ""

        self.assertIn(f"- new: {new} ", added)
        self.assertNotIn(evicted, added)
        self.eviction.evicted.clear()
        self.assertIsNone(self.added())

    def test_a_pending_list_that_cannot_be_read_at_a_prompt_keeps_what_was_noted(self) -> None:
        """Covers: B420"""
        pending = Pending(self.store())
        pending.hold(Item("0000000000a1", "mail", READ, "why", FOUND, PROMISE, "Kim Lee", "The budget sheet"))
        self.start()
        self.add(entry(1))
        with mock.patch("m2b.radar.cockpit_start.Pending.items", side_effect=PendingError("locked")):
            self.assertIn("- new: ", self.added() or "")
        pending.hold(Item("0000000000a2", "mail", READ, "why", FOUND, PROMISE, "Dana Whitfield", "The test plan"))

        added = self.added() or ""

        self.assertIn("- found by a sweep, waiting for the owner's yes: Dana Whitfield: The test plan\n", added)
        self.assertNotIn("Kim Lee", added)

    def test_more_changes_than_a_few_are_one_line_naming_the_radar(self) -> None:
        """Covers: B420"""
        self.start()
        self.add(
            *(entry(number, quotes=(f"Message {number}",)) for number in range(1, cockpit_session.MAX_CHANGES + 2))
        )

        added = self.added() or ""

        self.assertIn(cockpit_session.TOO_MANY.format(count=cockpit_session.MAX_CHANGES + 1), added)
        self.assertNotIn("- new:", added)

    def test_the_note_keeps_ids_and_never_who_or_what(self) -> None:
        """Covers: B420"""
        (kept,) = self.add(entry(1, who="Kim Lee", text="The slides"))
        self.start()

        noted = (self.machine.state_dir / cockpit_session.NOTES_FOLDER / f"{SESSION}.json").read_text(encoding="utf-8")

        self.assertIn(kept, noted)
        self.assertNotIn("Kim Lee", noted)
        self.assertNotIn("slides", noted)

    def test_another_folder_or_a_session_its_start_noted_nothing_for_gets_no_changes(self) -> None:
        """Covers: B420"""
        self.start()
        self.add(entry(1))

        self.assertIsNone(self.added(folder=str(self.home)))
        self.assertIsNone(self.added(session_id="b1e3c0de-0000-4000-8000-000000000000"))
        self.assertIsNotNone(self.added())

    def test_a_cockpit_folder_the_distillate_is_off_under_gets_no_changes(self) -> None:
        """Covers: B420"""
        self.start()
        self.add(entry(1))
        machine.set_machine_config_value(self.machine, "distillate.skip_under", [str(self.home)])

        self.assertIsNone(self.added())

    def test_a_topic_the_prompt_names_still_comes_with_its_radar_lines(self) -> None:
        """Covers: B420, B337"""
        self.write("memory/MEMORY.md", TOPICS)
        self.add(entry(1))
        self.start()
        self.add(entry(2, quotes=("Another message",)))

        added = self.added("How is Acme doing?") or ""

        self.assertIn(ACME_BLOCK, added)
        self.assertIn("#### Radar", added)
        self.assertIn(cockpit_session.HEADER, added)

    def test_the_changes_and_the_topics_together_stay_within_the_prompt_hooks_cap(self) -> None:
        """Covers: B420"""
        facts = "".join(f"- Fact {number} about Acme, written out at some length (acme.md)\n" for number in range(60))
        self.write("memory/MEMORY.md", TOPICS.replace(ACME_BLOCK, ACME_BLOCK + facts))
        self.start()
        self.add(*(entry(number, who="W" * 80, text="T" * 300, quotes=(f"M {number}",)) for number in range(1, 6)))

        added = self.added("How is Acme doing?") or ""

        changes = added[added.index(cockpit_session.HEADER) :]
        topics = added[: added.index(cockpit_session.HEADER)]
        blocks = topics.split("\n\n", 1)[1] if "\n\n" in topics else ""
        self.assertLessEqual(
            len(changes.encode("utf-8")) + len(blocks.encode("utf-8")), prompt_hook.MAX_ADDED_BYTES + 2
        )
        # The large topic does not fit beside the changes: it waits for a prompt with more room.
        self.assertNotIn("Fact 59", added)


class DayTest(CockpitSessionFixture):
    def test_the_day_comes_with_the_first_prompt_and_again_only_when_its_lines_change(self) -> None:
        """Covers: B421"""
        self.start()
        self.keep_day(
            a_day(
                tasks=[{"id": "t1", "title": "Pay the garage", "due": None, "overdue": True}],
                events=[
                    {
                        "title": "Choir rehearsal",
                        "start": f"{NOW.date()}T19:00:00+01:00",
                        "end": f"{NOW.date()}T21:00:00+01:00",
                        "all_day": False,
                    }
                ],
            )
        )

        first = self.added() or ""

        self.assertIn(f"Today, {NOW.date().isoformat()}, as the tab Cockpit read it at ", first)
        self.assertIn("- 19:00-21:00: Choir rehearsal\n", first)
        self.assertIn("- overdue: Pay the garage\n", first)
        self.keep_day(
            a_day(
                tasks=[{"id": "t1", "title": "Pay the garage", "due": None, "overdue": True}],
                events=[
                    {
                        "title": "Choir rehearsal",
                        "start": f"{NOW.date()}T19:00:00+01:00",
                        "end": f"{NOW.date()}T21:00:00+01:00",
                        "all_day": False,
                    }
                ],
            ),
            at=NOW + datetime.timedelta(minutes=5),
        )
        self.assertIsNone(self.added())
        self.keep_day(a_day())
        self.assertIn(cockpit_session.NOTHING_TODAY, self.added() or "")

    def test_a_day_read_before_today_is_one_line_with_when(self) -> None:
        """Covers: B421"""
        self.start()
        yesterday = NOW - datetime.timedelta(days=1)
        self.keep_day(
            a_day(date=yesterday.date().isoformat(), tasks=[{"id": "t1", "title": "Old task", "overdue": False}]),
            at=yesterday,
        )

        added = self.added() or ""

        self.assertIn(cockpit_session.DAY_NOT_TODAY.format(at=yesterday.strftime("%Y-%m-%d %H:%M")), added)
        self.assertNotIn("Old task", added)

    def test_a_follow_up_is_named_by_its_id_and_a_task_list_not_read_is_said(self) -> None:
        """Covers: B421"""
        self.start()
        self.keep_day(
            a_day(
                follow_ups=[{"id": "wait-0001", "who": "Kim Lee", "text": "x"}],
                tasks_not_read="locked",
                events=[{"title": "Garden day", "start": "", "end": "", "all_day": True}],
                events_not_read="the calendar app refused",
            )
        )

        added = self.added() or ""

        self.assertIn("- follow up: wait-0001\n", added)
        self.assertIn("- the task list could not be read\n", added)
        self.assertIn("- all day: Garden day\n", added)
        self.assertIn("- the calendar could not be read\n", added)
        self.assertNotIn("Kim Lee", added)
