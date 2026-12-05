"""The pull requests in ``m2b radar``: read with ``gh``, placed under the topic of their repository."""

from __future__ import annotations

import json
from typing import Any

from m2b import cli
from m2b.config import machine
from test_radar_entries import ACME
from test_radar_view import RadarViewTest

PORTAL = "### Acme portal (portal)\n- Repository: github.com/acme/portal (acme-portal.md)\n"


def pull(repository: str, number: int, title: str, author: str = "dana-whitfield", **extra: Any) -> dict[str, Any]:
    return {
        "repository": {"name": repository.split("/")[1], "nameWithOwner": repository},
        "number": number,
        "title": title,
        "url": f"https://github.com/{repository}/pull/{number}",
        "author": {"login": author, "id": "MDQ6", "is_bot": False, "type": "User", "url": ""},
        "updatedAt": "2026-11-29T09:15:00Z",
        "isDraft": False,
        **extra,
    }


REVIEW = pull("acme/portal", 12, "Add the CSV export")
MINE = pull("alex-moreau/garden-site", 7, "Fix the gallery", author="alex-moreau")


class RadarPullsTest(RadarViewTest):
    def setUp(self) -> None:
        super().setUp()
        (self.store_root / "memory" / "MEMORY.md").write_text(
            f"# Memory\n\n## Facts\n\n{ACME}{PORTAL}", encoding="utf-8"
        )

    def gh(self, review_requested: list[dict[str, Any]], authored: list[dict[str, Any]], exit_code: int = 0) -> None:
        state = {"review_requested": review_requested, "authored": authored, "exit": exit_code}
        self.gh_state.write_text(json.dumps(state), encoding="utf-8")

    def configure(self, **changes: Any) -> None:
        config = json.loads(self.machine.config_file.read_text(encoding="utf-8"))
        for section, values in changes.items():
            config.setdefault(section, {}).update(values)
        self.machine.config_file.write_text(json.dumps(config), encoding="utf-8")

    def calls(self) -> list[list[str]]:
        calls: list[list[str]] = json.loads(self.gh_state.read_text(encoding="utf-8")).get("calls", [])
        return calls


class PullRequestsTest(RadarPullsTest):
    def test_a_review_asked_of_you_waits_on_you_under_the_topic_of_its_repository_and_yours_you_wait_on(self) -> None:
        """Covers: B336"""
        self.gh([REVIEW], [MINE])

        answer = self.view()

        by_topic = {topic["topic"]: topic["pull_requests"] for topic in answer["topics"]}
        self.assertEqual(
            [(pull["repository"], pull["number"]) for pull in by_topic["Acme portal"]["review_requested"]],
            [("acme/portal", 12)],
        )
        self.assertEqual([pull["number"] for pull in by_topic[None]["authored"]], [7])
        self.assertNotIn("github", [item["source"] for item in answer["not_read"]])
        _, out, _ = self.run_command("radar", "--today", "2026-11-30")
        lines = out.splitlines()
        portal = lines.index("Acme portal")
        self.assertEqual(
            lines[portal + 1 : portal + 3],
            ["  Waits on you", "    pull request acme/portal#12  Add the CSV export: waits on your review"],
        )
        self.assertIn("    pull request alex-moreau/garden-site#7  Fix the gallery: your pull request, open", lines)
        self.assertEqual(
            [call[:3] for call in self.calls()[:2]],
            [["search", "prs", "--review-requested=@me"], ["search", "prs", "--author=@me"]],
        )
        self.assertTrue(all("--state=open" in call for call in self.calls()))

    def test_without_gh_each_reason_is_named_and_the_rest_is_shown(self) -> None:
        """Covers: B336"""
        entry = self.added(topic="Acme Ltd")["id"]
        for name, set_up, reason in (
            ("missing", lambda: self.configure(executables={"gh": str(self.bin / "no-gh")}), "gh not found"),
            ("not logged in", lambda: self.gh([REVIEW], [], exit_code=4), "gh not logged in"),
            ("failing", lambda: self.gh([REVIEW], [], exit_code=1), "gh failed"),
        ):
            with self.subTest(name):
                set_up()

                answer = self.view()

                self.assertIn({"source": "github", "reason": reason}, answer["not_read"])
                self.assertEqual([one["id"] for topic in answer["topics"] for one in topic["wait"]], [entry])
                self.assertEqual([topic["pull_requests"]["review_requested"] for topic in answer["topics"]], [[]])
                _, out, _ = self.run_command("radar", "--today", "2026-11-30")
                self.assertIn(f"github ({reason})", out)
                self.assertIn("Acme Ltd", out)
                self.configure(executables={"gh": str(self.bin / "gh")})
                self.gh([], [])

    def test_radar_github_off_asks_gh_nothing_and_says_so(self) -> None:
        """Covers: B336"""
        self.gh([REVIEW], [MINE])
        self.configure(radar={"github": False})

        answer = self.view()

        self.assertEqual(self.calls(), [])
        self.assertIn({"source": "github", "reason": "turned off"}, answer["not_read"])
        self.assertEqual(answer["topics"], [])

    def test_radar_github_is_a_switch_on_by_default(self) -> None:
        """Covers: B336"""
        config = json.loads(self.machine.config_file.read_text(encoding="utf-8"))
        self.assertTrue(machine.parse_machine_config(config, self.home).radar.github)
        code, _, err = self.run_command("settings", "set", "radar.github", "false")
        self.assertEqual(code, cli.EXIT_OK, err)
        config = json.loads(self.machine.config_file.read_text(encoding="utf-8"))
        self.assertEqual(config["radar"], {"github": False})
