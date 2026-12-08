"""The documentation's own promises: a page for every add-on, an entry to every part of the behavior
catalog, and links that lead somewhere."""

from __future__ import annotations

import json
import re
import unittest
from pathlib import Path

from m2b import cli
from m2b.addons import addon_names

from repo_tools import coverage_check, evals_page

REPO = Path(__file__).resolve().parents[3]
ADDONS_PAGE = REPO / "docs" / "addons.md"
ADDON_PAGES = REPO / "docs" / "addons"
BEHAVIOR_ENTRY = REPO / "docs" / "behavior.md"
COMMANDS_PAGE = REPO / "docs" / "commands.md"
PLUGIN = REPO / "plugins" / "m2b"
# The first cell of a table row that shows an ``m2b`` command: the words up to its first argument.
COMMAND_ROW = re.compile(r"^\| `m2b((?: [a-z][a-z-]*)+)[ `]", re.MULTILINE)
# A slash command the band's mod registers.
BAND_COMMAND = re.compile(r"^  name: '(m2b-[a-z-]+|cockpit)',$", re.MULTILINE)
# A Markdown link or image to a relative target, without its #anchor or title.
RELATIVE_LINK = re.compile(r"\]\((?!https?:|mailto:|#)<?([^)#\s>]+)>?(?:#[^)\s]*)?(?:\s+\"[^\"]*\")?\)")
# The same in HTML, as the README's header uses.
HTML_LINK = re.compile(r"(?:href|src)=\"(?!https?:|mailto:|#)([^\"#]+)")


def _documents() -> list[Path]:
    return [*REPO.glob("*.md"), *(REPO / "docs").rglob("*.md")]


def _relative_links(text: str) -> list[str]:
    return RELATIVE_LINK.findall(text) + HTML_LINK.findall(text)


class AddonsPageTest(unittest.TestCase):
    def test_every_addon_has_its_own_page_and_the_overview_links_it(self) -> None:
        overview = ADDONS_PAGE.read_text(encoding="utf-8")

        self.assertEqual(sorted(page.stem for page in ADDON_PAGES.glob("*.md")), sorted(addon_names()))
        self.assertEqual([name for name in addon_names() if f"](addons/{name}.md)" not in overview], [])

    def test_the_readme_links_the_page(self) -> None:
        readme = (REPO / "README.md").read_text(encoding="utf-8")

        self.assertTrue("](docs/addons.md)" in readme, "README.md does not link docs/addons.md")


class BehaviorCatalogTest(unittest.TestCase):
    def test_the_entry_links_every_part_and_holds_no_rule(self) -> None:
        entry = BEHAVIOR_ENTRY.read_text(encoding="utf-8")
        parts = [part.stem for part in coverage_check.BEHAVIOR_CATALOG.glob("*.md")]

        self.assertEqual([name for name in parts if f"](behavior/{name}.md)" not in entry], [])
        self.assertEqual(coverage_check.rule_ids(entry), [])

    def test_every_part_links_the_entry(self) -> None:
        parts = sorted(coverage_check.BEHAVIOR_CATALOG.glob("*.md"))

        self.assertEqual(
            [part.name for part in parts if "](../behavior.md)" not in part.read_text(encoding="utf-8")], []
        )


class CommandsPageTest(unittest.TestCase):
    def setUp(self) -> None:
        self.page = COMMANDS_PAGE.read_text(encoding="utf-8")

    def test_the_page_has_a_row_for_every_command_help_lists_and_for_no_other(self) -> None:
        documented = sorted(path.strip() for path in COMMAND_ROW.findall(self.page))

        self.assertEqual(documented, sorted(cli.command_paths()))

    def test_the_page_names_every_skill_with_a_colon(self) -> None:
        skills = sorted(skill.parent.name for skill in (PLUGIN / "skills").glob("*/SKILL.md"))

        self.assertTrue(skills)
        self.assertEqual([name for name in skills if f"`/m2b:{name}`" not in self.page], [])

    def test_the_page_names_every_command_of_the_band_with_a_dash(self) -> None:
        commands = sorted(
            name for source in (PLUGIN / "hooks").glob("*.ts*") for name in BAND_COMMAND.findall(source.read_text())
        )

        self.assertEqual(len(commands), 7, commands)
        self.assertEqual([name for name in commands if f"`/{name}" not in self.page], [])

    def test_the_readme_links_the_page(self) -> None:
        readme = (REPO / "README.md").read_text(encoding="utf-8")

        self.assertTrue("](docs/commands.md" in readme, "README.md does not link docs/commands.md")


class EvalsPageTest(unittest.TestCase):
    def setUp(self) -> None:
        self.page = evals_page.PAGE.read_text(encoding="utf-8")
        self.cases = sorted(evals_page.suite_cases(evals_page.EVALS))

    def test_the_results_have_a_row_for_every_case_of_the_suite_and_no_other(self) -> None:
        results = self.page.partition(evals_page.BLOCK_START)[2].partition(evals_page.BLOCK_END)[0]

        self.assertEqual(re.findall(r"^\| `([a-z-]+)` \|", results, re.MULTILINE), self.cases)

    def test_the_page_says_what_every_case_asks(self) -> None:
        described = self.page.partition(evals_page.BLOCK_END)[2]

        self.assertEqual(sorted(re.findall(r"^\| `([a-z-]+)` \|", described, re.MULTILINE)), self.cases)

    def test_the_results_name_the_run_they_come_from(self) -> None:
        for fact in ("Day", "m2b", "Claude Code", "Model", "Runs"):
            with self.subTest(fact=fact):
                self.assertRegex(self.page, rf"(?m)^\| {fact} \| \S.* \|$")

    def test_the_readme_links_the_page(self) -> None:
        readme = (REPO / "README.md").read_text(encoding="utf-8")

        self.assertTrue("](docs/evals.md)" in readme, "README.md does not link docs/evals.md")


class TestLevelsPageTest(unittest.TestCase):
    """The map of the costly checks names each one, so a new one cannot go without its level."""

    def setUp(self) -> None:
        self.page = (REPO / "docs" / "test-levels.md").read_text(encoding="utf-8")

    def test_the_page_names_every_model_scenario(self) -> None:
        scenarios = sorted(path.parent.name for path in (REPO / "tests" / "e2e").glob("*/model.json"))

        self.assertTrue(scenarios)
        self.assertEqual([name for name in scenarios if f"`{name}`" not in self.page], [])

    def test_the_page_names_every_eval_case_and_every_wording(self) -> None:
        cases = sorted(
            path.parent.name for folder in ("evals", "evals-wordings") for path in (PLUGIN / folder).glob("*/case.yaml")
        )

        self.assertTrue(cases)
        self.assertEqual([name for name in cases if f"`{name}`" not in self.page], [])

    def test_contributing_states_the_levels_and_links_the_page(self) -> None:
        contributing = (REPO / "CONTRIBUTING.md").read_text(encoding="utf-8")

        self.assertIn("\n## Test levels\n", contributing)
        self.assertIn("](docs/test-levels.md)", contributing)


class ChangelogTest(unittest.TestCase):
    def test_the_changelog_has_a_section_for_the_version_in_the_manifest(self) -> None:
        """A release pull request that forgets its section fails before the tag finds no notes."""
        manifest = json.loads((PLUGIN / ".claude-plugin" / "plugin.json").read_text(encoding="utf-8"))
        changelog = (REPO / "CHANGELOG.md").read_text(encoding="utf-8")

        self.assertRegex(changelog, rf"(?m)^## \[{re.escape(manifest['version'])}\] - \d{{4}}-\d{{2}}-\d{{2}}$")


class LinkTest(unittest.TestCase):
    def test_every_relative_link_in_the_docs_names_a_file_that_exists(self) -> None:
        broken = [
            f"{document.relative_to(REPO)}: {target}"
            for document in _documents()
            for target in _relative_links(document.read_text(encoding="utf-8"))
            if not (document.parent / target).exists()
        ]

        self.assertEqual(broken, [])


if __name__ == "__main__":
    unittest.main()
