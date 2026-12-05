"""A topic's open entries of the radar, below the topic where it comes into a session."""

from __future__ import annotations

import datetime
import unittest
from pathlib import Path

from m2b import hooks, prompt_hook
from m2b.notes.memory_index import RADAR_IN_TOPIC, Topic, TopicBlock, item_counts
from m2b.radar import brief
from m2b.radar.entries import ASK, PROMISE, QUOTED, WAIT, Entry, Radar
from m2b.store.folder import FolderStore
from m2b.store.guard import DatalessGuard
from test_hooks import ACME_BLOCK, TOPICS, HookFixture
from test_prompt_hook import PromptHookFixture

AT = datetime.datetime(2026, 11, 28, 14, 2, tzinfo=datetime.timezone(datetime.timedelta(hours=1)))
QUOTE = "I'll send the signed plan by Wednesday"
ACME = TopicBlock(Topic("Acme Ltd", ("Acme", "Kim Lee")), ACME_BLOCK)


def entry(number: int, kind: str = WAIT, topic: str | None = "Acme Ltd", **fields: object) -> Entry:
    values: dict[str, object] = {
        "id": f"{kind}-{number:04d}",
        "kind": kind,
        "who": "Dana Whitfield",
        "text": f"The signed test plan, part {number}",
        "source": "mail-work",
        "at": AT + datetime.timedelta(days=number),
        "level": QUOTED,
        "quotes": (QUOTE,),
        "topic": topic,
        **fields,
    }
    return Entry(**values)  # type: ignore[arg-type]


def add_to(store_root: Path, temp: Path, *entries: Entry) -> list[str]:
    radar = Radar(FolderStore(store_root, temp, DatalessGuard(False)))
    return [radar.add(one).id for one in entries]


class LineTest(unittest.TestCase):
    def test_a_line_says_the_kind_the_other_side_what_and_a_day_never_the_quote(self) -> None:
        """Covers: B337"""
        lines = [
            brief.line(entry(1, PROMISE, who="Kim Lee", text="The slides", due=datetime.date(2026, 12, 4))),
            brief.line(entry(2, ASK, text="Decide on the export format")),
            brief.line(entry(3, follow_up=datetime.date(2026, 12, 3))),
        ]

        self.assertEqual(
            lines,
            [
                "- you promised Kim Lee: The slides (due 2026-12-04)\n",
                "- Dana Whitfield asked you: Decide on the export format (since 2026-11-30)\n",
                "- you wait on Dana Whitfield: The signed test plan, part 3 (follow up 2026-12-03)\n",
            ],
        )
        self.assertNotIn(QUOTE, "".join(lines))

    def test_twelve_open_entries_bring_eight_lines_and_four_more(self) -> None:
        """Covers: B337"""
        shown = brief.with_radar(ACME, {"acme ltd": [entry(number) for number in range(12, 0, -1)]})

        radar = shown.text.split(f"{RADAR_IN_TOPIC}\n", 1)[1].splitlines()
        self.assertTrue(shown.text.startswith(ACME_BLOCK))
        self.assertEqual(len(radar), 9)
        self.assertEqual(radar[-1], "+4 more")
        # The earliest day first.
        self.assertIn("part 1 ", radar[0])

    def test_a_topic_near_four_kb_keeps_its_facts_and_brings_fewer_lines(self) -> None:
        """Covers: B337"""
        facts = "".join(f"- Fact {number} about Acme, written out at some length (acme.md)\n" for number in range(66))
        large = TopicBlock(ACME.topic, ACME_BLOCK + facts)
        self.assertLess(len(large.text.encode("utf-8")), brief.MAX_TOPIC_BYTES)

        shown = brief.with_radar(large, {"acme ltd": [entry(number) for number in range(1, 13)]})

        self.assertTrue(shown.text.startswith(large.text))
        self.assertLessEqual(len(shown.text.encode("utf-8")), brief.MAX_TOPIC_BYTES)
        radar = shown.text[len(large.text) :].splitlines()
        self.assertEqual(radar[0], RADAR_IN_TOPIC)
        self.assertLess(len(radar) - 2, brief.MAX_LINES)
        self.assertRegex(radar[-1], r"\A\+\d+ more\Z")
        self.assertEqual(item_counts(shown), item_counts(large))

    def test_a_topic_with_no_room_left_comes_as_it_is(self) -> None:
        """Covers: B337"""
        full = TopicBlock(ACME.topic, ACME_BLOCK + "- x (x.md)\n" * 400)

        self.assertEqual(brief.with_radar(full, {"acme ltd": [entry(1)]}), full)


class RoomTest(unittest.TestCase):
    def test_at_the_session_start_a_topic_that_fits_only_without_its_radar_comes_without_it(self) -> None:
        """Covers: B337"""
        rich = brief.with_radar(ACME, {"acme ltd": [entry(number) for number in range(1, 9)]})
        general = "# Memory\n\n## Facts\n\n- Dana likes old maps (dana.md)\n"
        room = len(general) + len(hooks._topic_line([ACME])) + len(ACME.text) + 10

        body, shown, cut = hooks._session_view(general, [ACME], [(rich, ACME)], room)

        self.assertEqual((shown, cut), ([ACME], False))
        self.assertTrue(body.endswith(ACME.text))
        body, shown, cut = hooks._session_view(general, [ACME], [(rich, ACME)], room + len(rich.text))
        self.assertEqual((shown, cut), ([rich], False))

    def test_before_a_prompt_the_radar_of_one_topic_keeps_no_other_topic_out(self) -> None:
        """Covers: B337"""
        facts = "".join(f"- A fact about the topic, written out at some length {n} (t.md)\n" for n in range(28))
        first = TopicBlock(Topic("First", ("first",)), "### First (first)\n" + facts)
        second = TopicBlock(Topic("Second", ("second",)), "### Second (second)\n" + facts)
        self.assertLess(len(first.text) + len(second.text), prompt_hook.MAX_ADDED_BYTES)
        rich = brief.with_radar(first, {"first": [entry(number, topic="First") for number in range(1, 9)]})
        self.assertGreater(len(rich.text) + len(second.text), prompt_hook.MAX_ADDED_BYTES)

        taken = prompt_hook._within_cap([(rich, first), (second, second)])

        self.assertEqual(taken, [first, second])
        self.assertEqual(prompt_hook._within_cap([(rich, first)]), [rich])


class SessionStartTest(HookFixture):
    def setUp(self) -> None:
        super().setUp()
        self.set_up()
        self.write("memory/MEMORY.md", TOPICS)
        self.project = str(self.home / "tasks" / "kim-lee-export")

    def test_the_topic_the_session_starts_in_comes_with_its_open_entries_and_without_a_closed_one(self) -> None:
        """Covers: B337"""
        temp = self.store_root.parent / "temp"
        temp.mkdir()
        open_one, closed, elsewhere = add_to(
            self.store_root,
            temp,
            entry(1, text="The signed test plan"),
            entry(2, PROMISE, text="The slides for Kim"),
            entry(3, topic="Riverside Choir", text="The choir's new dates"),
        )
        Radar(FolderStore(self.store_root, temp, DatalessGuard(False))).close(closed, "sent", None, None)

        _, out, _ = self.hook("distillate", CLAUDE_PROJECT_DIR=self.project)

        self.assertIn(
            f"{ACME_BLOCK}{RADAR_IN_TOPIC}\n- you wait on Dana Whitfield: The signed test plan (since 2026-11-29)\n",
            out,
        )
        self.assertNotIn("The slides for Kim", out)
        self.assertNotIn("The choir's new dates", out)
        self.assertNotIn(QUOTE, out)
        self.assertTrue(open_one and elsewhere)


class PromptTest(PromptHookFixture):
    def test_a_topic_a_prompt_names_comes_with_its_open_entries(self) -> None:
        """Covers: B337"""
        temp = self.store_root.parent / "temp"
        temp.mkdir()
        add_to(self.store_root, temp, entry(1, ASK, text="Decide on the export format"))

        added = self.added("What does Kim Lee need from me?") or ""

        self.assertIn(
            f"{RADAR_IN_TOPIC}\n- Dana Whitfield asked you: Decide on the export format (since 2026-11-29)\n", added
        )
        self.assertNotIn(QUOTE, added)

    def test_a_radar_that_cannot_be_read_leaves_the_topic_as_it_was(self) -> None:
        """Covers: B337"""
        (self.store_root / "radar").mkdir()
        (self.store_root / "radar" / "wait-broken.md").write_text("---\nkind: wait\n", encoding="utf-8")

        added = self.added("What does Kim Lee need from me?") or ""

        self.assertIn("Kim Lee leads Acme's IT", added)
        self.assertNotIn(RADAR_IN_TOPIC, added)
