"""What a sweep run found but could not file waits for the owner's yes: ``radar/pending/``."""

from __future__ import annotations

from typing import Any
from unittest import mock

from m2b import cli
from m2b.radar import from_session, pending, sweep_run
from m2b.store.base import EvictedFileError
from m2b.store.folder import FolderStore
from test_radar_from_session import SAID, FromSessionTest
from test_session_places import answer
from test_sessions import at, typed

WRITTEN = "2026-03-02T14:02:00+01:00"
KEY = "sk-ant-api03-" + "x" * 40


class PendingTest(FromSessionTest):
    """A sweep run in m2b's folder for sweeps, with radar.add off and a source of the owner's list."""

    def setUp(self) -> None:
        super().setUp()
        self.set_up(calendar="none", radar={"add": False})
        self.folder = sweep_run.sweep_folder(self.machine)
        self.folder.mkdir(parents=True)
        (self.store_root / "radar").mkdir(exist_ok=True)
        (self.store_root / "radar" / "sources.md").write_text("## Mail\n\nRead mail/ with Read.\n", encoding="utf-8")
        self.environ[sweep_run.SWEEP_RUN_VARIABLE] = "1"

    def in_the_sweep(self, *records: dict[str, Any]) -> None:
        self.session(*[{**record, "cwd": str(self.folder)} for record in records])

    def pending(self) -> list[dict[str, Any]]:
        answer: list[dict[str, Any]] = self.run_json("radar", "pending", "--json")
        return answer

    def as_owner(self, *arguments: str) -> tuple[int, str, str]:
        """A command of the owner's own: outside a sweep run and outside a session's shell."""
        marked = self.environ.pop(sweep_run.SWEEP_RUN_VARIABLE, None)
        try:
            return self.run_command(*arguments)
        finally:
            if marked is not None:
                self.environ[sweep_run.SWEEP_RUN_VARIABLE] = marked


class WhatWaitsTest(PendingTest):
    def test_words_only_in_claudes_answer_wait_with_who_text_source_time_and_words(self) -> None:
        """Covers: B365"""
        self.in_the_sweep(typed("/m2b:radar sweep", at(9)), answer(f"The mail says: {SAID}.", at(9, 1)))

        code, out, err = self.call(quote=SAID, source="mail", at=WRITTEN)

        self.assertEqual(code, cli.EXIT_OK, err)
        (item,) = self.pending()
        self.assertEqual(out, f"pending {item['id']}\n")
        self.assertEqual(
            (item["kind"], item["who"], item["text"], item["source"], item["at"], item["words"]),
            ("promise", "Kim Lee", "The slides", "mail", WRITTEN, SAID),
        )
        self.assertIn("Claude", item["why"])
        self.assertEqual(self.entries(), [])

    def test_an_item_the_run_is_unsure_of_waits_without_a_check_of_its_words(self) -> None:
        """Covers: B365"""
        self.in_the_sweep(typed("/m2b:radar sweep", at(9)))

        code, _, err = self.call(quote=SAID, source="mail", at=WRITTEN, unsure=True)

        self.assertEqual(code, cli.EXIT_OK, err)
        (item,) = self.pending()
        self.assertEqual((item["words"], item["why"]), (SAID, from_session.pending.UNSURE))
        self.assertEqual(self.entries(), [])

    def test_an_entry_past_the_limit_of_a_session_waits(self) -> None:
        """Covers: B365"""
        said = [f"I will send report number {n} to Kim" for n in range(from_session.PER_SESSION + 1)]
        self.in_the_sweep(*self.read_notes("\n".join(said)))

        for n, words in enumerate(said):
            code, _, err = self.call(quote=words, text=f"Report {n}", who=f"Reader {n}", source="mail", at=WRITTEN)
            self.assertEqual(code, cli.EXIT_OK, err)

        self.assertEqual(len(self.entries()), from_session.PER_SESSION)
        (item,) = self.pending()
        self.assertEqual((item["text"], item["words"]), (f"Report {from_session.PER_SESSION}", said[-1]))
        self.assertIn("limit", item["why"])

    def test_a_credential_near_it_keeps_only_source_and_time(self) -> None:
        """Covers: B365"""
        self.in_the_sweep(typed("/m2b:radar sweep", at(9)))

        code, out, err = self.call(quote=f"{SAID} {KEY}", source="mail", at=WRITTEN)

        self.assertEqual(code, cli.EXIT_OK, err)
        (item,) = self.pending()
        self.assertEqual((item["source"], item["at"]), ("mail", WRITTEN))
        self.assertEqual((item["kind"], item["who"], item["text"], item["words"]), (None, None, None, None))
        self.assertIn("credential", item["why"])
        self.assertNotIn(KEY, out + err)

    def test_a_sweep_session_puts_at_most_ten_items_in_the_list(self) -> None:
        """Covers: B365"""
        self.in_the_sweep(typed("/m2b:radar sweep", at(9)))
        for n in range(from_session.PENDING_PER_SESSION):
            code, _, err = self.call(quote=f"{SAID} number {n}", source="mail", at=WRITTEN, unsure=True)
            self.assertEqual(code, cli.EXIT_OK, err)

        code, _, err = self.call(quote=f"{SAID} once more", source="mail", at=WRITTEN, unsure=True)

        self.assertEqual(code, cli.EXIT_PROBLEM)
        self.assertIn("pending list", err)
        self.assertEqual(len(self.pending()), from_session.PENDING_PER_SESSION)

    def test_an_item_without_its_source_does_not_wait(self) -> None:
        """Covers: B365"""
        self.in_the_sweep(typed("/m2b:radar sweep", at(9)))
        code, _, err = self.call(quote=SAID, unsure=True)
        self.assertEqual(code, cli.EXIT_PROBLEM)
        self.assertIn("source and at", err)
        self.assertEqual(self.pending(), [])

    def test_the_same_item_found_again_waits_once(self) -> None:
        """Covers: B365"""
        self.in_the_sweep(typed("/m2b:radar sweep", at(9)))
        first = self.call(quote=SAID, source="mail", at=WRITTEN, unsure=True)
        second = self.call(quote=SAID, source="mail", at=WRITTEN, unsure=True)
        self.assertEqual(first[1], second[1])
        self.assertEqual(len(self.pending()), 1)

    def test_outside_a_sweep_run_nothing_waits_and_unsure_is_refused(self) -> None:
        """Covers: B365"""
        self.set_up(calendar="none", radar={"add": True})
        del self.environ[sweep_run.SWEEP_RUN_VARIABLE]
        self.session(typed("what does the screenshot say?", at(9)), answer(f"It says: {SAID}.", at(9, 1)))

        refused = self.call(quote=SAID)
        unsure = self.call(quote=SAID, unsure=True)

        self.assertEqual(refused[0], cli.EXIT_PROBLEM)
        self.assertEqual(unsure[0], cli.EXIT_PROBLEM)
        self.assertIn("unsure", unsure[2])
        self.assertEqual(self.pending(), [])


class AnswerTest(PendingTest):
    def setUp(self) -> None:
        super().setUp()
        self.in_the_sweep(typed("/m2b:radar sweep", at(9)))

    def one_waits(self, **given: Any) -> str:
        code, out, err = self.call(**{"quote": SAID, "source": "mail", "at": WRITTEN, "unsure": True, **given})
        self.assertEqual(code, cli.EXIT_OK, err)
        return out.split()[1]

    def test_keep_files_the_entry_as_confirmed_with_its_words(self) -> None:
        """Covers: B366"""
        item = self.one_waits()

        code, out, err = self.as_owner("radar", "pending", "keep", item)

        self.assertEqual(code, cli.EXIT_OK, err)
        (entry,) = self.entries()
        self.assertEqual(out, f"kept {entry['id']}\n")
        self.assertEqual(
            (entry["kind"], entry["who"], entry["text"], entry["source"], entry["at"], entry["level"], entry["quotes"]),
            ("promise", "Kim Lee", "The slides", "mail", WRITTEN, "confirmed", [SAID]),
        )
        self.assertEqual(self.pending(), [])

    def test_drop_removes_it(self) -> None:
        """Covers: B366"""
        item = self.one_waits()

        code, out, err = self.as_owner("radar", "pending", "drop", item)

        self.assertEqual(code, cli.EXIT_OK, err)
        self.assertEqual(out, f"dropped {item}\n")
        self.assertEqual((self.pending(), self.entries()), ([], []))

    def test_an_item_answered_and_found_again_does_not_come_back(self) -> None:
        """Covers: B366"""
        for answer_with in ("keep", "drop"):
            with self.subTest(answer_with):
                words = f"{SAID}, {answer_with} it"
                item = self.one_waits(quote=words)
                answered = self.as_owner("radar", "pending", answer_with, item)
                self.assertEqual(answered[0], cli.EXIT_OK, answered[2])

                code, out, err = self.call(quote=words, source="mail", at=WRITTEN, unsure=True)

                self.assertEqual(code, cli.EXIT_OK, err)
                self.assertEqual(out, f"answered {item}\n")
                self.assertEqual(self.pending(), [])

    def test_an_item_with_a_credential_can_be_dropped_not_kept(self) -> None:
        """Covers: B366"""
        _, out, _ = self.call(quote=f"{SAID} {KEY}", source="mail", at=WRITTEN)
        item = out.split()[1]

        kept = self.as_owner("radar", "pending", "keep", item)
        dropped = self.as_owner("radar", "pending", "drop", item)

        self.assertEqual(kept[0], cli.EXIT_USAGE)
        self.assertIn("no words", kept[2])
        self.assertEqual(dropped[0], cli.EXIT_OK, dropped[2])

    def test_keep_and_drop_are_the_owners_own(self) -> None:
        """Covers: B366"""
        item = self.one_waits()
        for verb in ("keep", "drop"):
            with self.subTest(verb):
                code, _, err = self.run_command("radar", "pending", verb, item)
                self.assertNotEqual(code, cli.EXIT_OK)
                self.assertIn("sweep run", err)
        self.environ.pop(sweep_run.SWEEP_RUN_VARIABLE)
        self.environ["CLAUDECODE"] = "1"
        code, _, err = self.run_command("radar", "pending", "keep", item)
        self.assertEqual(code, cli.EXIT_USAGE)
        self.assertIn("inside Claude Code", err)
        self.assertEqual(len(self.pending()), 1)

    def test_an_unknown_item_is_named(self) -> None:
        """Covers: B366"""
        code, _, err = self.as_owner("radar", "pending", "drop", "0123456789ab")
        self.assertEqual(code, cli.EXIT_USAGE)
        self.assertIn("0123456789ab", err)

    def test_the_view_counts_what_waits(self) -> None:
        """Covers: B366"""
        self.one_waits()
        _, out, _ = self.as_owner("radar", "--json", "--today", "2026-03-04")
        self.assertIn('"pending"', out)
        _, out, _ = self.as_owner("radar", "--today", "2026-03-04")
        self.assertIn("1 found by a sweep waits for your yes", out)

    def test_an_item_out_of_reach_is_left_out_and_the_view_still_shows(self) -> None:
        """Covers: B366"""
        self.one_waits()
        read = FolderStore.read_bytes

        def evicted(store: FolderStore, relative: str) -> bytes:
            if relative.startswith(pending.FOLDER):
                raise EvictedFileError(relative)
            return read(store, relative)

        with mock.patch.object(FolderStore, "read_bytes", evicted):
            code, out, err = self.as_owner("radar", "--json", "--today", "2026-03-04")
        self.assertEqual(code, cli.EXIT_OK, err)
        self.assertIn('"pending": []', out)
