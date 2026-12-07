"""The fenced sweep run: the command m2b starts it with, and who counts as such a run."""

from __future__ import annotations

import json
import os
import stat
import sys
import tempfile
import time
import unittest
from pathlib import Path
from typing import Any

from m2b import cli
from m2b.curate.model import FENCE_ENVIRONMENT, MODEL_RUNNER_VARIABLE
from m2b.paths import MachinePaths
from m2b.radar import sweep_run
from m2b.radar.sources import parse_sources
from test_radar_entries import RadarCommandTest

PLUGIN = Path("/plugins/m2b")
SOURCES = """# Sources

## Mail

Read the inbox and the sent folder.
Tools: mcp__acme_mail__list_messages, mcp__acme_mail__get_message

## Chat

Read the team chat.
Tools: mcp__acme_chat__get_thread, mcp__acme_chat__post_message

## Files

Read the folder notes/ with Read and Glob.
"""


def command() -> list[str]:
    sources, _ = parse_sources(SOURCES)
    return sweep_run.sweep_command("claude", PLUGIN, sources, "sonnet", 120, 3.0)


def values_of(flag: str, words: list[str]) -> list[str]:
    """The words after ``flag`` up to the next flag."""
    start = words.index(flag) + 1
    end = next((index for index in range(start, len(words)) if words[index].startswith("--")), len(words))
    return words[start:end]


class SweepCommandTest(unittest.TestCase):
    """Covers: B358"""

    def test_the_run_starts_the_sweep_skill_headless_with_its_model_turns_and_budget(self) -> None:
        words = command()
        self.assertEqual(["claude", "-p", "/m2b:radar sweep"], words[:3])
        self.assertEqual(["sonnet"], values_of("--model", words))
        self.assertEqual(["120"], values_of("--max-turns", words))
        self.assertEqual(["3"], values_of("--max-budget-usd", words))
        self.assertEqual([str(PLUGIN)], values_of("--plugin-dir", words))

    def test_nobody_answers_a_permission_and_nothing_runs_that_is_not_allowed(self) -> None:
        words = command()
        self.assertEqual(["dontAsk"], values_of("--permission-mode", words))
        self.assertEqual(["none"], values_of("--permission-prompts", words))

    def test_the_built_in_tools_are_the_six_a_sweep_reads_with(self) -> None:
        self.assertEqual(["Skill,Bash,Read,Glob,Grep,ToolSearch"], values_of("--tools", command()))

    def test_the_allow_list_is_the_sweeps_own_and_the_tools_of_sources_not_refused(self) -> None:
        allowed = values_of("--allowedTools", command())
        self.assertEqual(
            [
                "Skill(m2b:radar)",
                "Bash(m2b radar sweep)",
                "Bash(m2b radar checked *)",
                "Bash(m2b radar held *)",
                "Bash(m2b radar)",
                "mcp__m2b__radar",
                "Read",
                "Glob",
                "Grep",
                "mcp__acme_mail__list_messages",
                "mcp__acme_mail__get_message",
            ],
            allowed,
        )
        self.assertNotIn("mcp__acme_chat__get_thread", allowed)

    def test_only_the_folders_own_settings_load_and_the_transcript_is_kept(self) -> None:
        words = command()
        # The user's allow rules, plugins and MCP servers stay out; the account's connectors come
        # without them. The quote check reads the transcript.
        self.assertEqual(["project"], values_of("--setting-sources", words))
        self.assertNotIn("--no-session-persistence", words)
        self.assertNotIn("--strict-mcp-config", words)
        self.assertEqual(["stream-json"], values_of("--output-format", words))
        self.assertIn("--verbose", words)

    def test_the_environment_carries_the_fence_switches_and_marks_the_run(self) -> None:
        environment = sweep_run.sweep_environment({"PATH": "/usr/bin", sweep_run.SWEEP_RUN_VARIABLE: "0"})
        self.assertEqual("/usr/bin", environment["PATH"])
        for name, value in FENCE_ENVIRONMENT.items():
            self.assertEqual(value, environment[name])
        self.assertEqual("1", environment[sweep_run.SWEEP_RUN_VARIABLE])


class SweepSessionTest(unittest.TestCase):
    """Covers: B358"""

    def setUp(self) -> None:
        self.home = Path(tempfile.mkdtemp())
        self.machine = MachinePaths(self.home)
        self.folder = sweep_run.sweep_folder(self.machine)
        self.folder.mkdir(parents=True)
        self.marked = {sweep_run.SWEEP_RUN_VARIABLE: "1"}

    def test_the_run_is_a_sweep_session_where_it_worked_only_in_m2bs_folder_for_sweeps(self) -> None:
        self.assertTrue(sweep_run.is_sweep_session(self.marked, (str(self.folder),), self.machine))

    def test_a_session_without_the_mark_is_none(self) -> None:
        self.assertFalse(sweep_run.is_sweep_session({}, (str(self.folder),), self.machine))

    def test_a_marked_session_that_worked_elsewhere_too_is_none(self) -> None:
        elsewhere = str(self.home / "project")
        self.assertFalse(sweep_run.is_sweep_session(self.marked, (elsewhere,), self.machine))
        self.assertFalse(sweep_run.is_sweep_session(self.marked, (str(self.folder), elsewhere), self.machine))

    def test_a_marked_session_whose_folders_are_unknown_is_none(self) -> None:
        self.assertFalse(sweep_run.is_sweep_session(self.marked, (), self.machine))

    def test_a_folder_below_the_sweep_folder_is_not_it(self) -> None:
        below = self.folder / "inner"
        below.mkdir()
        self.assertFalse(sweep_run.is_sweep_session(self.marked, (str(below),), self.machine))


FAKE_CLAUDE = """#!{python}
import json, os, sys
spec = json.load(open(os.environ["SWEEP_FAKE_SPEC"]))
with open(os.environ["SWEEP_FAKE_SPEC"] + ".called", "w") as record:
    json.dump({{"argv": sys.argv[1:], "cwd": os.getcwd(), "mark": os.environ.get("M2B_RADAR_SWEEP_RUN")}}, record)
for line in spec["lines"]:
    print(json.dumps(line), flush=True)
"""
SESSION = "5d1e2f3a-0000-4b6c-9d7e-8f9a0b1c2d3e"
INIT = {
    "type": "system",
    "subtype": "init",
    "session_id": SESSION,
    "permissionMode": "dontAsk",
    "tools": [*sweep_run.BUILT_IN_TOOLS, "mcp__acme_mail__list_messages", "mcp__acme_mail__send_mail"],
    "mcp_servers": [{"name": "acme_mail", "status": "connected"}],
}
DONE = {
    "type": "result",
    "subtype": "success",
    "is_error": False,
    "num_turns": 16,
    "total_cost_usd": 0.98,
    "permission_denials": [],
}


class SweepRunCommandTest(RadarCommandTest):
    """Covers: B359"""

    def setUp(self) -> None:
        super().setUp()
        (self.store_root / "radar" / "sources.md").write_text(SOURCES, encoding="utf-8")
        self.spec = self.bin / "sweep.json"
        fake = self.bin / "fake-claude"
        fake.write_text(FAKE_CLAUDE.format(python=sys.executable), encoding="utf-8")
        fake.chmod(fake.stat().st_mode | stat.S_IXUSR)
        self.environ[MODEL_RUNNER_VARIABLE] = str(fake)
        self.environ["SWEEP_FAKE_SPEC"] = str(self.spec)

    def lines(self, *lines: dict[str, Any]) -> None:
        self.spec.write_text(json.dumps({"lines": list(lines)}), encoding="utf-8")

    def called(self) -> dict[str, Any]:
        found: dict[str, Any] = json.loads(Path(f"{self.spec}.called").read_text(encoding="utf-8"))
        return found

    def test_a_run_starts_fenced_in_m2bs_folder_for_sweeps_and_says_how_it_ended(self) -> None:
        self.lines(INIT, DONE)
        code, out, err = self.run_command("radar", "sweep", "--run")
        self.assertEqual(cli.EXIT_OK, code, err)
        called = self.called()
        self.assertEqual(os.path.realpath(sweep_run.sweep_folder(self.machine)), os.path.realpath(called["cwd"]))
        self.assertEqual("1", called["mark"])
        self.assertEqual(["-p", "/m2b:radar sweep"], called["argv"][:2])
        self.assertEqual(["dontAsk"], values_of("--permission-mode", ["claude", *called["argv"]]))
        allowed = values_of("--allowedTools", ["claude", *called["argv"]])
        self.assertIn("mcp__acme_mail__list_messages", allowed)
        self.assertNotIn("mcp__acme_chat__get_thread", allowed)
        self.assertIn("swept", out)
        self.assertIn("16 turns", out)
        self.assertIn("0.98 USD", out)

    def test_a_built_in_tool_beyond_the_six_stops_the_run(self) -> None:
        self.lines({**INIT, "tools": [*INIT["tools"], "Write"]}, DONE)
        code, _, err = self.run_command("radar", "sweep", "--run")
        self.assertEqual(cli.EXIT_PROBLEM, code)
        self.assertIn("Write", err)

    def test_a_run_that_would_ask_or_skip_permissions_is_stopped(self) -> None:
        self.lines({**INIT, "permissionMode": "default"}, DONE)
        code, _, err = self.run_command("radar", "sweep", "--run")
        self.assertEqual(cli.EXIT_PROBLEM, code)
        self.assertIn("dontAsk", err)

    def test_a_run_that_never_said_its_tools_is_unproven(self) -> None:
        self.lines(DONE)
        code, _, err = self.run_command("radar", "sweep", "--run")
        self.assertEqual(cli.EXIT_PROBLEM, code)
        self.assertIn("unproven", err)

    def test_a_run_past_its_budget_fails_and_names_it(self) -> None:
        self.lines(INIT, {**DONE, "subtype": "error_max_budget_usd", "is_error": True})
        code, _, err = self.run_command("radar", "sweep", "--run")
        self.assertEqual(cli.EXIT_PROBLEM, code)
        self.assertIn("budget", err)

    def test_the_calls_the_fence_denied_are_named(self) -> None:
        denied = {"tool_name": "mcp__acme_mail__send_mail", "tool_input": {"to": "x@example.com"}}
        self.lines(INIT, {**DONE, "permission_denials": [denied]})
        code, out, err = self.run_command("radar", "sweep", "--run")
        self.assertEqual(cli.EXIT_OK, code, err)
        self.assertIn("denied: mcp__acme_mail__send_mail", out)

    def test_the_chain_prints_a_line_a_run_and_ends_when_a_run_moved_nothing(self) -> None:
        """Covers: B361"""
        self.lines(INIT, DONE)
        code, out, err = self.run_command("radar", "sweep", "--chain")
        self.assertEqual(cli.EXIT_PROBLEM, code)
        self.assertTrue(out.startswith("swept in"), out)
        self.assertIn("sweep failed after 1 run", err)
        self.assertIn("moved no source", err)
        self.assertIn("chat stopped", err)

    def transcript(self) -> Path:
        folder = sweep_run.transcripts_folder(self.machine, self.environ)
        (folder / SESSION / "tool-results").mkdir(parents=True)
        path = folder / f"{SESSION}.jsonl"
        path.write_text('{"type": "user"}\n', encoding="utf-8")
        return path

    def test_a_clean_run_removes_its_transcript(self) -> None:
        """Covers: B364"""
        path = self.transcript()
        self.lines(INIT, DONE)
        code, _, err = self.run_command("radar", "sweep", "--run")
        self.assertEqual(cli.EXIT_OK, code, err)
        self.assertFalse(path.exists())
        self.assertFalse((path.parent / SESSION).exists())

    def test_with_keep_sweep_transcripts_on_a_clean_run_keeps_its_transcript(self) -> None:
        """Covers: B364"""
        code, _, err = self.run_command("settings", "set", "radar.keep_sweep_transcripts", "true")
        self.assertEqual(cli.EXIT_OK, code, err)
        path = self.transcript()
        self.lines(INIT, DONE)
        code, _, err = self.run_command("radar", "sweep", "--run")
        self.assertEqual(cli.EXIT_OK, code, err)
        self.assertTrue(path.exists())

    def test_a_failed_run_keeps_its_transcript(self) -> None:
        """Covers: B364"""
        path = self.transcript()
        self.lines(INIT, {**DONE, "subtype": "error_max_budget_usd", "is_error": True})
        code, _, _ = self.run_command("radar", "sweep", "--run")
        self.assertEqual(cli.EXIT_PROBLEM, code)
        self.assertTrue(path.exists())

    def test_a_run_starts_by_removing_transcripts_older_than_seven_days(self) -> None:
        """Covers: B364"""
        folder = sweep_run.transcripts_folder(self.machine, self.environ)
        folder.mkdir(parents=True)
        old = folder / "6e2f3a4b-0000-4b6c-9d7e-8f9a0b1c2d3e.jsonl"
        recent = folder / "7f3a4b5c-0000-4b6c-9d7e-8f9a0b1c2d3e.jsonl"
        for path, days in ((old, 8), (recent, 6)):
            path.write_text('{"type": "user"}\n', encoding="utf-8")
            moment = time.time() - days * 24 * 3600
            os.utime(path, (moment, moment))
        self.lines(INIT, DONE)
        code, _, err = self.run_command("radar", "sweep", "--run")
        self.assertEqual(cli.EXIT_OK, code, err)
        self.assertFalse(old.exists())
        self.assertTrue(recent.exists())

    def test_a_run_stopped_at_its_start_still_names_its_session(self) -> None:
        """Covers: B364"""
        self.lines({**INIT, "tools": [*INIT["tools"], "Write"]}, DONE)
        run = sweep_run.run_sweep([str(self.bin / "fake-claude")], self.machine, self.environ)
        self.assertIsNotNone(run.error)
        self.assertEqual(SESSION, run.session)

    def test_one_run_or_a_chain_not_both(self) -> None:
        code, _, _ = self.run_command("radar", "sweep", "--run", "--chain")
        self.assertEqual(cli.EXIT_USAGE, code)

    def test_a_sweep_run_cannot_start_another(self) -> None:
        self.environ[sweep_run.SWEEP_RUN_VARIABLE] = "1"
        code, _, err = self.run_command("radar", "sweep", "--run")
        self.assertEqual(cli.EXIT_PROBLEM, code)
        self.assertIn("sweep run", err)
        self.assertFalse(Path(f"{self.spec}.called").exists())

    def test_without_claude_the_run_cannot_start(self) -> None:
        self.environ[MODEL_RUNNER_VARIABLE] = str(self.bin / "no-such-claude")
        code, _, err = self.run_command("radar", "sweep", "--run")
        self.assertEqual(cli.EXIT_UNREACHABLE, code)
        self.assertIn("no-such-claude", err)


if __name__ == "__main__":
    unittest.main()
