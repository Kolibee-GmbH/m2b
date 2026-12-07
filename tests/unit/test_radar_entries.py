"""The radar's entries: one file each under ``radar/``, added, closed, reopened and edited by ``m2b radar``."""

from __future__ import annotations

import datetime
import json
from typing import Any

from m2b import cli, proposals
from test_commands import CommandTest

ACME = "### Acme Ltd (Acme, Kim Lee)\n- Kim Lee leads Acme's IT (kim-lee.md)\n"
DISTILLATE = f"# Memory\n\n## Facts\n\n{ACME}"
# The sources an entry can name, besides the built-in ones.
SOURCES = "# Sources\n\n## Mail (work)\n\nRead mail/.\n\n## Chat\n\nRead chat/.\n"
QUOTE = "I'll send the signed plan by Wednesday"
AT = "2026-11-28T14:02:00+01:00"


class RadarCommandTest(CommandTest):
    def setUp(self) -> None:
        super().setUp()
        self.set_up()
        (self.store_root / "memory").mkdir()
        (self.store_root / "memory" / "MEMORY.md").write_text(DISTILLATE, encoding="utf-8")
        (self.store_root / "radar").mkdir()
        (self.store_root / "radar" / "sources.md").write_text(SOURCES, encoding="utf-8")
        (self.store_root / "memory" / "kim-lee.md").write_text("# Kim Lee\n\n- Leads Acme's IT.\n", encoding="utf-8")

    def add(self, *extra: str, kind: str = "wait", quote: str | None = QUOTE, **options: str) -> tuple[int, str, str]:
        fields = {
            "who": "Dana Whitfield",
            "text": "The signed test plan for the export",
            "source": "mail-work",
            "at": AT,
            **options,
        }
        arguments = ["radar", "add", "--kind", kind]
        for key, value in fields.items():
            arguments += [f"--{key.replace('_', '-')}", value]
        if quote is not None:
            arguments += ["--quote", quote]
        return self.run_command(*arguments, *extra)

    def added(self, *extra: str, **options: Any) -> dict[str, Any]:
        code, out, err = self.add(*extra, "--json", **options)
        self.assertEqual(code, cli.EXIT_OK, err)
        answer: dict[str, Any] = json.loads(out)
        return answer

    def files(self) -> list[str]:
        folder = self.store_root / "radar"
        return sorted(path.name for path in folder.glob("*.md") if path.name != "sources.md")

    def text_of(self, entry_id: str) -> str:
        return (self.store_root / "radar" / f"{entry_id}.md").read_text(encoding="utf-8")


class AddTest(RadarCommandTest):
    def test_an_entry_is_one_file_with_its_fields_its_text_and_its_quote(self) -> None:
        """Covers: B328"""
        answer = self.added("--topic", "Acme Ltd", "--follow-up", "2026-12-03")

        self.assertTrue(answer["added"])
        self.assertEqual(self.files(), [f"{answer['id']}.md"])
        text = self.text_of(answer["id"])
        for line in (
            "kind: wait",
            "topic: Acme Ltd",
            "who: Dana Whitfield",
            "source: mail-work",
            f"at: {AT}",
            "level: quoted",
            "state: open",
            "follow_up: 2026-12-03",
        ):
            self.assertIn(f"\n{line}\n", text)
        self.assertTrue(text.endswith(f"---\nThe signed test plan for the export\n> {QUOTE}\n"), text)

    def test_the_same_add_twice_gives_one_file(self) -> None:
        """Covers: B328"""
        first = self.added()
        second = self.added()

        self.assertEqual(second, {"id": first["id"], "added": False})
        self.assertEqual(self.files(), [f"{first['id']}.md"])

    def test_the_same_quote_from_two_sources_gives_one_file(self) -> None:
        """Covers: B328"""
        first = self.added()
        # Typographic quotes, other spaces and case: still the same words.
        second = self.added(source="chat", quote="i\u2019ll  send the signed plan\nby Wednesday ")

        self.assertEqual(second["id"], first["id"])
        self.assertEqual(self.files(), [f"{first['id']}.md"])
        self.assertIn("source: mail-work\n", self.text_of(first["id"]))

    def test_the_same_quote_of_another_kind_is_another_entry(self) -> None:
        """Covers: B328"""
        wait = self.added()
        promise = self.added(kind="promise", who="Kim Lee")

        self.assertNotEqual(wait["id"], promise["id"])
        self.assertEqual(len(self.files()), 2)

    def test_the_same_words_with_who_name_the_other_side_of_an_entry_that_had_none(self) -> None:
        """Covers: B350"""
        first = self.added(kind="promise", who="someone")
        second = self.added(kind="promise", who="Kim Lee")

        self.assertEqual(second, {"id": first["id"], "added": False})
        self.assertIn("\nwho: Kim Lee\n", self.text_of(first["id"]))

    def test_the_same_words_leave_a_named_other_side_as_it_is(self) -> None:
        """Covers: B350"""
        first = self.added(kind="promise", who="Kim Lee")
        self.added(kind="promise", who="Dana Whitfield")
        self.added(kind="promise", who="someone")

        self.assertIn("\nwho: Kim Lee\n", self.text_of(first["id"]))

    def test_a_reworded_entry_to_the_same_person_on_the_same_day_is_refused_until_the_caller_says(self) -> None:
        """Covers: B329"""
        first = self.added(kind="promise")

        code, out, err = self.add(kind="promise", quote="You get the signed plan from me on Wednesday")

        self.assertEqual((code, out), (cli.EXIT_PROBLEM, ""))
        self.assertIn(f"exists as {first['id']}", err)
        self.assertEqual(len(self.files()), 1)

        same = self.added(
            "--same-as", first["id"], kind="promise", quote="You get the signed plan from me on Wednesday"
        )
        self.assertEqual(same, {"id": first["id"], "added": False})
        self.assertTrue(
            self.text_of(first["id"]).endswith(f"> {QUOTE}\n\n> You get the signed plan from me on Wednesday\n")
        )
        (entry,) = self.run_json("radar", "list")
        self.assertEqual(entry["quotes"], [QUOTE, "You get the signed plan from me on Wednesday"])

        other = self.added("--new", kind="promise", quote="And the export by Friday")
        self.assertTrue(other["added"])
        self.assertEqual(len(self.files()), 2)

    def test_another_person_another_day_or_a_closed_entry_is_no_near_duplicate(self) -> None:
        """Covers: B329"""
        first = self.added(kind="promise")

        self.assertTrue(self.added(kind="promise", who="Kim Lee", quote="Plan by Wednesday, Kim")["added"])
        self.assertTrue(self.added(kind="promise", at="2026-11-29T09:00:00+01:00", quote="Plan tomorrow")["added"])
        self.assertEqual(
            self.run_command("radar", "close", first["id"], "--outcome", "sent on Wednesday")[0], cli.EXIT_OK
        )
        self.assertTrue(self.added(kind="promise", quote="Next plan by Wednesday")["added"])

    def test_words_added_as_further_evidence_answer_their_entry_when_added_again(self) -> None:
        """Covers: B328"""
        first = self.added(kind="promise")
        self.added("--same-as", first["id"], kind="promise", quote="You get the signed plan on Wednesday")
        self.run_command("radar", "close", first["id"], "--outcome", "sent")

        again = self.added(kind="promise", quote="You get the signed plan on Wednesday", at="2026-12-04T10:00:00+01:00")

        self.assertEqual(again, {"id": first["id"], "added": False})
        self.assertEqual(len(self.files()), 1)

    def test_same_as_an_entry_that_does_not_exist_or_of_another_kind_is_refused(self) -> None:
        """Covers: B329"""
        first = self.added(kind="promise")
        for extra, kind in ((("--same-as", "promise-000000000000"), "promise"), (("--same-as", first["id"]), "wait")):
            with self.subTest(extra=extra, kind=kind):
                code, _, err = self.add(*extra, kind=kind, quote="Another wording")
                self.assertNotEqual(code, cli.EXIT_OK, err)
        self.assertEqual(len(self.files()), 1)

    def test_an_entry_needs_a_quote_or_the_owners_yes(self) -> None:
        """Covers: B330"""
        code, _, err = self.add(quote=None)

        self.assertEqual(code, cli.EXIT_USAGE, err)
        self.assertEqual(self.files(), [])

        confirmed = self.added("--confirmed", quote=None)
        self.assertIn("level: confirmed\n", self.text_of(confirmed["id"]))

    def test_the_owners_yes_and_a_close_are_refused_inside_claude_code(self) -> None:
        """Covers: B330"""
        first = self.added()
        self.environ["CLAUDECODE"] = "1"

        code, _, err = self.add("--confirmed", quote=None, text="Something else")
        self.assertEqual(code, cli.EXIT_USAGE, err)
        self.assertIn("Claude Code", err)
        code, _, err = self.run_command("radar", "close", first["id"], "--outcome", "done")
        self.assertEqual(code, cli.EXIT_USAGE, err)
        self.assertIn("state: open\n", self.text_of(first["id"]))
        # A quoted entry can be added from a session: the quote is its evidence.
        self.assertTrue(self.added(quote="Send me the plan by Friday", who="Kim Lee")["added"])

    def test_bad_fields_are_usage_errors_and_write_nothing(self) -> None:
        """Covers: B328"""
        for options in (
            {"kind": "maybe"},
            {"at": "2026-11-28 14:02"},
            {"at": "2026-11-28T14:02:00"},
            {"text": "two\nlines"},
            {"who": " "},
            {"topic": "Nowhere Ltd"},
        ):
            with self.subTest(options=options):
                kind = options.pop("kind", "wait")
                code, _, err = self.add(kind=kind, **options)
                self.assertEqual(code, cli.EXIT_USAGE, err)
                self.assertNotIn("Traceback", err)
        for extra, kind in ((("--due", "2026-12-03"), "wait"), (("--follow-up", "2026-12-03"), "promise")):
            with self.subTest(extra=extra):
                code, _, err = self.add(*extra, kind=kind)
                self.assertEqual(code, cli.EXIT_USAGE, err)
        self.assertEqual(self.files(), [])


CAPTURE_NAME = "20261128T081500Z-cli-a1b2.md"
KEPT_AT = datetime.datetime(2026, 11, 29, 8, 0, tzinfo=datetime.timezone.utc)
CAPTURE_WORDS = "Kim Lee still owes us the signed test plan; she said it comes by Wednesday."


class FromACaptureTest(RadarCommandTest):
    """``--capture``: the filing of the inbox adds an entry from what a capture says, in code checked."""

    def capture(
        self, body: str = CAPTURE_WORDS, kind: str | None = None, name: str = CAPTURE_NAME, fields: str = ""
    ) -> None:
        folder = self.store_root / "inbox"
        folder.mkdir(exist_ok=True)
        extra = (f"kind: {kind}\n" if kind else "") + fields
        (folder / name).write_text(
            f"---\ncreated: 2026-11-28T09:15:00+01:00\nsource: cli\n{extra}---\n{body}\n", encoding="utf-8"
        )

    def from_capture(self, *extra: str, quote: str = "she said it comes by Wednesday") -> tuple[int, str, str]:
        return self.run_command(
            "radar",
            "add",
            "--kind",
            "wait",
            "--who",
            "Kim Lee",
            "--text",
            "The signed test plan",
            "--capture",
            CAPTURE_NAME,
            "--quote",
            quote,
            *extra,
        )

    def test_an_entry_from_a_capture_takes_its_source_and_its_time_from_the_capture(self) -> None:
        """Covers: B346"""
        self.capture()

        code, out, err = self.from_capture("--follow-up", "2026-12-03")

        self.assertEqual(code, cli.EXIT_OK, err)
        text = self.text_of(out.strip())
        for line in ("kind: wait", "who: Kim Lee", "source: capture", "at: 2026-11-28T09:15:00+01:00", "level: quoted"):
            self.assertIn(line, text)
        self.assertIn("> she said it comes by Wednesday", text)

    def test_the_quote_is_found_in_the_capture_whatever_its_case_spaces_and_quotation_marks(self) -> None:
        """Covers: B346"""
        self.capture(body="Kim Lee said: \u201cthe signed plan   comes by Wednesday\u201d.")

        code, _, err = self.from_capture(quote='"The signed plan comes by Wednesday"')

        self.assertEqual(code, cli.EXIT_OK, err)

    def test_a_quote_the_capture_does_not_hold_adds_nothing(self) -> None:
        """Covers: B346"""
        self.capture()

        code, _, err = self.from_capture(quote="she sent the plan on Monday")

        self.assertEqual(code, cli.EXIT_USAGE)
        self.assertIn("does not stand in", err)
        self.assertEqual(self.files(), [])

    def test_a_quote_of_fewer_than_three_words_adds_nothing_though_the_capture_holds_it(self) -> None:
        """Covers: B346"""
        self.capture()

        code, _, err = self.from_capture(quote="Kim Lee")

        self.assertEqual(code, cli.EXIT_USAGE)
        self.assertIn("at least", err)
        self.assertEqual(self.files(), [])

    def test_the_source_capture_is_refused_without_the_capture_it_names(self) -> None:
        """Covers: B346"""
        code, _, err = self.add(source="capture")

        self.assertEqual(code, cli.EXIT_USAGE)
        self.assertIn("--capture", err)
        self.assertEqual(self.files(), [])

    def test_a_worklog_note_gives_no_entry(self) -> None:
        """Covers: B346"""
        self.capture(kind="worklog")

        code, _, err = self.from_capture()

        self.assertEqual(code, cli.EXIT_USAGE)
        self.assertIn("worklog", err)
        self.assertEqual(self.files(), [])

    def kept(self, kind: str) -> None:
        """A capture harvest wrote from a kept proposal of ``kind``, and that proposal in the store."""
        key = "0123456789ab"
        day = datetime.date(2026, 11, 28)
        entry = proposals.Entry(kind, "Kim Lee's signed test plan", "comes by Wednesday", day, "kept", KEPT_AT)
        proposals.save(self.store, proposals.Proposals({key: entry}))
        self.capture(fields=f"source: proposal\nfrom_proposal: {key}\n")

    def test_a_capture_harvest_wrote_from_a_kept_commitment_gives_no_entry(self) -> None:
        """Covers: B356"""
        self.kept("commitment")

        code, _, err = self.from_capture()

        self.assertEqual(code, cli.EXIT_USAGE)
        self.assertIn("as without the radar", err)
        self.assertEqual(self.files(), [])

    def test_a_capture_of_a_kept_agreement_still_gives_its_entry(self) -> None:
        """Covers: B356"""
        self.kept("agreement")

        code, _, err = self.from_capture()

        self.assertEqual((code, err), (0, ""))
        self.assertEqual(len(self.files()), 1)

    def test_a_capture_that_is_not_in_the_inbox_gives_no_entry(self) -> None:
        """Covers: B346"""
        for name in ("20261128T081500Z-cli-ffff.md", "../memory/kim-lee.md"):
            code, _, err = self.run_command(
                "radar",
                "add",
                "--kind",
                "wait",
                "--who",
                "Kim Lee",
                "--text",
                "The plan",
                "--capture",
                name,
                "--quote",
                "Leads Acme's IT",
            )
            self.assertEqual(code, cli.EXIT_USAGE, name)
            self.assertIn("inbox", err)
        self.assertEqual(self.files(), [])

    def test_source_and_time_come_from_the_capture_alone_and_are_needed_without_it(self) -> None:
        """Covers: B346"""
        self.capture()

        code, _, err = self.from_capture("--source", "mail-work")
        self.assertEqual(code, cli.EXIT_USAGE)
        self.assertIn("--capture", err)

        code, _, err = self.run_command(
            "radar", "add", "--kind", "wait", "--who", "Kim", "--text", "x", "--quote", QUOTE
        )
        self.assertEqual(code, cli.EXIT_USAGE)
        self.assertIn("--source", err)
        self.assertEqual(self.files(), [])


class ChangeTest(RadarCommandTest):
    def test_close_takes_an_outcome_and_reopen_undoes_it(self) -> None:
        """Covers: B331"""
        entry_id = self.added()["id"]

        code, _, err = self.run_command("radar", "close", entry_id, "--outcome", " ")
        self.assertEqual(code, cli.EXIT_USAGE, err)
        self.assertIn("state: open\n", self.text_of(entry_id))

        self.assertEqual(
            self.run_command(
                "radar",
                "close",
                entry_id,
                "--outcome",
                "plan received",
                "--evidence",
                "Here is the signed plan",
                "--evidence-at",
                "2026-12-02T08:15:00+01:00",
            )[0],
            cli.EXIT_OK,
        )
        (closed,) = self.run_json("radar", "list", "--include-closed")
        self.assertEqual(
            {key: closed[key] for key in ("state", "outcome", "evidence", "evidence_at")},
            {
                "state": "closed",
                "outcome": "plan received",
                "evidence": "Here is the signed plan",
                "evidence_at": "2026-12-02T08:15:00+01:00",
            },
        )
        self.assertIsNotNone(closed["closed"])
        self.assertEqual(self.run_json("radar", "list"), [])

        self.assertEqual(self.run_command("radar", "reopen", entry_id)[0], cli.EXIT_OK)
        (reopened,) = self.run_json("radar", "list")
        self.assertEqual(
            {key: reopened[key] for key in ("state", "closed", "outcome", "evidence")},
            {"state": "open", "closed": None, "outcome": None, "evidence": None},
        )

    def test_edit_changes_text_who_topic_and_days_and_keeps_when_and_the_quote(self) -> None:
        """Covers: B331"""
        entry_id = self.added("--follow-up", "2026-12-03")["id"]

        code, _, err = self.run_command(
            "radar",
            "edit",
            entry_id,
            "--text",
            "The signed plan for the Acme export",
            "--who",
            "Dana Whitfield (Acme)",
            "--topic",
            "Acme Ltd",
            "--follow-up",
            "none",
        )

        self.assertEqual(code, cli.EXIT_OK, err)
        (entry,) = self.run_json("radar", "list")
        self.assertEqual(
            {key: entry[key] for key in ("id", "text", "who", "topic", "follow_up", "at", "quotes")},
            {
                "id": entry_id,
                "text": "The signed plan for the Acme export",
                "who": "Dana Whitfield (Acme)",
                "topic": "Acme Ltd",
                "follow_up": None,
                "at": AT,
                "quotes": [QUOTE],
            },
        )

    def test_an_unknown_entry_is_a_problem(self) -> None:
        """Covers: B331"""
        for arguments in (
            ("close", "wait-0123456789ab", "--outcome", "done"),
            ("reopen", "wait-0123456789ab"),
            ("edit", "wait-0123456789ab", "--text", "x"),
            ("edit", "../tasks/x", "--text", "x"),
        ):
            with self.subTest(arguments=arguments):
                code, out, err = self.run_command("radar", *arguments)
                self.assertEqual((code, out), (cli.EXIT_PROBLEM, ""), err)

    def test_due_lists_the_open_waits_whose_day_came_or_that_were_not_checked_for_three_days(self) -> None:
        """Covers: B331"""
        due_today = self.added("--follow-up", "2026-12-03", quote="by the 3rd")["id"]
        self.added("--follow-up", "2026-12-10", quote="by the 10th", at="2026-12-02T09:00:00+01:00")
        unchecked = self.added(quote="some day", who="Kim Lee", at="2026-11-20T09:00:00+01:00")["id"]
        self.added(kind="promise", quote="I'll call", who="Alex Moreau")

        found = self.run_json("radar", "due", "--today", "2026-12-03")

        self.assertEqual(sorted(entry["id"] for entry in found), sorted([due_today, unchecked]))

    def test_a_wait_held_against_its_source_and_still_open_is_due_again_three_days_later(self) -> None:
        """Covers: B331"""
        wait = self.added("--follow-up", "2026-12-03", quote="by the 3rd", at="2026-11-20T09:00:00+01:00")["id"]

        code, _, err = self.run_command("radar", "held", wait, "--at", "2026-12-03T10:00:00+01:00")

        self.assertEqual(code, cli.EXIT_OK, err)
        self.assertIn("checked: 2026-12-03T10:00:00+01:00", self.text_of(wait))
        self.assertEqual(self.run_json("radar", "due", "--today", "2026-12-05"), [])
        self.assertEqual([entry["id"] for entry in self.run_json("radar", "due", "--today", "2026-12-06")], [wait])

    def test_a_wait_held_before_its_follow_up_day_is_due_on_that_day(self) -> None:
        """Covers: B331"""
        wait = self.added("--follow-up", "2026-12-03", quote="by the 3rd", at="2026-11-30T09:00:00+01:00")["id"]
        self.run_command("radar", "held", wait, "--at", "2026-12-01T10:00:00+01:00")

        self.assertEqual(self.run_json("radar", "due", "--today", "2026-12-02"), [])
        self.assertEqual([entry["id"] for entry in self.run_json("radar", "due", "--today", "2026-12-03")], [wait])

    def test_held_moves_only_forward_and_takes_only_an_open_wait(self) -> None:
        """Covers: B331"""
        wait = self.added(quote="by the 3rd")["id"]
        promise = self.added(kind="promise", quote="I'll call", who="Alex Moreau")["id"]
        self.run_command("radar", "held", wait, "--at", "2026-12-03T10:00:00+01:00")

        code, _, _ = self.run_command("radar", "held", wait, "--at", "2026-12-01T10:00:00+01:00")
        self.assertEqual(code, cli.EXIT_OK)
        self.assertIn("checked: 2026-12-03T10:00:00+01:00", self.text_of(wait))
        for arguments in ((promise,), (wait, "--at", "2026-12-04T10:00:00")):
            with self.subTest(arguments=arguments):
                code, _, err = self.run_command("radar", "held", *arguments)
                self.assertEqual(code, cli.EXIT_USAGE, err)


class StoreTest(RadarCommandTest):
    def test_an_entry_file_that_cannot_be_read_and_a_conflict_copy_are_named_in_every_list(self) -> None:
        """Covers: B328"""
        kept = self.added("--follow-up", "2026-12-01")["id"]
        broken = self.store_root / "radar" / "wait-0123456789ab.md"
        broken.write_text("---\nkind: wait\n---\nNo who, no source\n", encoding="utf-8")
        copy = self.store_root / "radar" / f"{kept} (Alex's conflicted copy 2026-12-01).md"
        copy.write_text(self.text_of(kept).replace("state: open", "state: closed"), encoding="utf-8")

        for arguments in (("radar", "list", "--json"), ("radar", "due", "--today", "2026-12-03", "--json")):
            with self.subTest(arguments=arguments):
                code, out, err = self.run_command(*arguments)

                self.assertEqual(code, cli.EXIT_OK, err)
                self.assertEqual([entry["id"] for entry in json.loads(out)], [kept])
                self.assertIn("wait-0123456789ab.md", err)
                self.assertIn("conflicted copy", err)
                self.assertEqual(len(err.splitlines()), 2, err)

    def test_lint_finds_nothing_in_a_store_with_entries(self) -> None:
        """Covers: B328"""
        without = self.run_command("lint", "scan", "--json")
        self.added()

        self.assertEqual(without[0], cli.EXIT_OK, without[2])
        self.assertEqual(self.run_command("lint", "scan", "--json"), without)
