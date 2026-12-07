"""The line ``Tools:`` of a source in ``radar/sources.md``: the tools a fenced sweep may read it with."""

from __future__ import annotations

import json
import unittest

from m2b.radar.sources import parse_sources, tools_refusal
from test_radar_entries import RadarCommandTest

MAIL_READ = "mcp__acme_mail__list_messages"
MAIL_GET = "mcp__acme_mail__get_message"
CHAT_THREAD = "mcp__acme_chat__get_thread"


def source_with(tools_line: str) -> str:
    return f"# Sources\n\n## Mail\n\nRead the inbox and the sent folder.\n{tools_line}\n"


class ToolsLineTest(unittest.TestCase):
    """Covers: B357"""

    def test_the_tools_of_a_source_are_the_names_its_line_gives_in_order(self) -> None:
        sources, _ = parse_sources(source_with(f"Tools: `{MAIL_READ}`, {MAIL_GET} {CHAT_THREAD}"))
        self.assertEqual((MAIL_READ, MAIL_GET, CHAT_THREAD), sources[0].tools)
        self.assertIsNone(sources[0].refused)

    def test_a_source_without_the_line_has_no_tools_of_its_own_and_is_read(self) -> None:
        sources, _ = parse_sources("# Sources\n\n## Mail\n\nRead the folder mail/ with Read and Glob.\n")
        self.assertEqual((), sources[0].tools)
        self.assertIsNone(sources[0].refused)

    def test_a_wildcard_leaves_the_source_unread_with_why(self) -> None:
        for name in ("mcp__acme_mail__*", "mcp__acme_mail__list_?", "*"):
            with self.subTest(name=name):
                refusal = tools_refusal((MAIL_READ, name))
                self.assertIsNotNone(refusal)
                self.assertIn(name, refusal or "")
                self.assertIn("wildcard", refusal or "")

    def test_a_name_that_is_no_tool_of_a_connector_leaves_the_source_unread(self) -> None:
        for name in ("Bash", "Bash(curl *)", "WebFetch", "Write", "Agent", "mcp__acme_mail"):
            with self.subTest(name=name):
                refusal = tools_refusal((name,))
                self.assertIsNotNone(refusal)
                self.assertIn(name, refusal or "")

    def test_a_tool_whose_name_writes_leaves_the_source_unread_naming_the_word(self) -> None:
        writing = {
            "mcp__acme_chat__post_message": "post",
            "mcp__acme_chat__add_reaction": "add",
            "mcp__acme_mail__sendmail": "sendmail",
            "mcp__acme_mail__replyall": "replyall",
            "mcp__acme_files__sharepoint_search": "sharepoint",
            "mcp__acme_mail__create_draft": "create",
            "mcp__acme_mail__send_mail": "send",
            "mcp__acme_mail__sendMail": "send",
            "mcp__acme_mail__reply_all": "reply",
            "mcp__acme_mail__forward-message": "forward",
            "mcp__acme_mail__list_drafts": "drafts",
            "mcp__acme_code__update_issue": "update",
            "mcp__acme_mail__move_to_folder": "move",
            "mcp__acme_mail__delete_thread": "delete",
            "mcp__acme_mail__archive": "archive",
            "mcp__acme_files__upload_file": "upload",
            "mcp__acme_files__sharing_link": "sharing",
            "mcp__acme_chat__invitation": "invitation",
            "mcp__acme_chat__replies_create": "replies",
            "mcp__acme_mail__trash_thread": "trash",
            "mcp__acme_mail__mark_message_spam": "mark",
            "mcp__acme_mail__label_message": "label",
            "mcp__acme_mail__unlabel_thread": "unlabel",
            "mcp__acme_mail__modify_labels": "modify",
            "mcp__acme_mail__remove_member": "remove",
            "mcp__acme_files__rename_item": "rename",
            "mcp__acme_mail__respond_to_event": "respond",
            "mcp__acme_files__copy_file": "copy",
            "mcp__acme_mail__set_vacation": "set",
        }
        for name, word in writing.items():
            with self.subTest(name=name):
                refusal = tools_refusal((MAIL_READ, name))
                self.assertIsNotNone(refusal)
                self.assertIn(name, refusal or "")
                self.assertIn(f"'{word}'", refusal or "")

    def test_reading_tools_of_any_service_pass(self) -> None:
        reading = (
            MAIL_READ,
            MAIL_GET,
            CHAT_THREAD,
            "mcp__acme_mail__search_messages",
            "mcp__acme_chat__list_channel_messages",
            "mcp__acme_code__get_pull_request",
            "mcp__acme_mail__read_resource",
        )
        self.assertIsNone(tools_refusal(reading))

    def test_a_refused_line_is_kept_on_the_source_with_its_tools(self) -> None:
        sources, _ = parse_sources(source_with(f"Tools: {MAIL_READ}, mcp__acme_mail__send_mail"))
        self.assertEqual((MAIL_READ, "mcp__acme_mail__send_mail"), sources[0].tools)
        self.assertIn("mcp__acme_mail__send_mail", sources[0].refused or "")

    def test_the_line_is_found_in_any_case_and_two_lines_add_up(self) -> None:
        sources, _ = parse_sources(source_with(f"tools: {MAIL_READ}\nTOOLS: {MAIL_GET}"))
        self.assertEqual((MAIL_READ, MAIL_GET), sources[0].tools)

    def test_an_empty_line_names_no_tool(self) -> None:
        sources, _ = parse_sources(source_with("Tools:"))
        self.assertEqual((), sources[0].tools)
        self.assertIsNone(sources[0].refused)


class ToolsInTheSweepTest(RadarCommandTest):
    """Covers: B357"""

    def setUp(self) -> None:
        super().setUp()
        text = (
            "# Sources\n\n## Mail\n\nRead the inbox.\n"
            f"Tools: {MAIL_READ}, {MAIL_GET}\n\n"
            "## Chat\n\nRead the team chat.\nTools: mcp__acme_chat__*\n"
        )
        (self.store_root / "radar" / "sources.md").write_text(text, encoding="utf-8")

    def test_the_sweep_names_each_sources_tools_and_why_one_is_not_read(self) -> None:
        code, out, err = self.run_command("radar", "sweep")
        self.assertEqual(0, code, err)
        answer = json.loads(out)
        by_slug = {source["slug"]: source for source in answer["sources"]}
        self.assertEqual([MAIL_READ, MAIL_GET], by_slug["mail"]["tools"])
        self.assertIsNone(by_slug["mail"]["refused"])
        self.assertEqual(["mcp__acme_chat__*"], by_slug["chat"]["tools"])
        self.assertIn("wildcard", by_slug["chat"]["refused"])

    def test_the_list_of_sources_says_which_is_not_read_and_why(self) -> None:
        code, out, _ = self.run_command("radar", "sources")
        self.assertEqual(0, code)
        chat_line = next(line for line in out.splitlines() if line.startswith("chat "))
        self.assertIn("not read:", chat_line)
        self.assertIn("wildcard", chat_line)


if __name__ == "__main__":
    unittest.main()
