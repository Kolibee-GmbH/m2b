"""The fenced sweep run: the command m2b starts it with, and who counts as such a run."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from m2b.curate.model import FENCE_ENVIRONMENT
from m2b.paths import MachinePaths
from m2b.radar import sweep_run
from m2b.radar.sources import parse_sources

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
                "Skill",
                "Bash(m2b radar *)",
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

    def test_the_users_settings_load_and_the_transcript_is_kept(self) -> None:
        words = command()
        # The account's connectors come with the user's settings; the quote check reads the transcript.
        self.assertNotIn("--setting-sources", words)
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


if __name__ == "__main__":
    unittest.main()
