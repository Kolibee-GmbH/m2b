"""The pull requests of a Bitbucket Data Center in ``m2b radar``: read from the server with the owner's token."""

from __future__ import annotations

import json
import shlex
import socket
import ssl
import subprocess
import sys
import unittest
import urllib.error
import urllib.request
from typing import Any
from unittest import mock

from bitbucket_stand_in import DASHBOARD, ELSEWHERE, SERVER_WORDS, StandIn, pull
from locations import PLUGIN_ROOT
from m2b import cli
from m2b.config import machine
from m2b.radar import bitbucket, cockpit
from test_radar_entries import ACME
from test_radar_pulls import MINE, PORTAL, REVIEW, RadarPullsTest

# Invented, and in no form a real token has.
TOKEN = "sb-test-not-a-token"
BILLING = "### Acme billing (billing)\n- Repository: git.acme.example/scm/acme/billing (acme-billing.md)\n"
LEDGER = "### Acme ledger (ledger)\n- Repository: git.acme.example/acme/ledger (acme-ledger.md)\n"


class BitbucketTest(RadarPullsTest):
    def setUp(self) -> None:
        super().setUp()
        (self.store_root / "memory" / "MEMORY.md").write_text(
            f"# Memory\n\n## Facts\n\n{ACME}{PORTAL}{BILLING}{LEDGER}", encoding="utf-8"
        )
        self.server = StandIn(TOKEN)
        self.server.start()
        self.addCleanup(self.server.stop)
        self.token_state = self.bin.parent / "token.json"
        self.token_command = shlex.quote(self.fake_program("token", "fake_token.py", self.token_state))
        self.token()
        self.configure(radar={"bitbucket_url": self.server.address, "bitbucket_token_command": self.token_command})

    def token(self, **state: Any) -> None:
        self.token_state.write_text(json.dumps({"token": TOKEN, **state}), encoding="utf-8")

    def token_calls(self) -> int:
        calls: int = json.loads(self.token_state.read_text(encoding="utf-8")).get("calls", 0)
        return calls

    def review(self, slug: str = "billing", number: int = 31, title: str = "Round the totals", **extra: Any) -> Any:
        return pull(self.server.address, "ACME", slug, number, title, **extra)

    def mine(self) -> Any:
        return pull(self.server.address, "~alex", "sketches", 4, "Try the new layout", author=("alex", "Alex Moreau"))

    def not_read(self, answer: dict[str, Any]) -> list[str]:
        return [item["reason"] for item in answer["not_read"] if item["source"] == "bitbucket"]

    def unset(self, key: str) -> None:
        config = json.loads(self.machine.config_file.read_text(encoding="utf-8"))
        del config["radar"][key]
        self.machine.config_file.write_text(json.dumps(config), encoding="utf-8")

    def read(self) -> tuple[dict[str, Any], str]:
        """The radar's answer, and with it everything it printed: as JSON, as text and on standard error."""
        _, as_json, json_err = self.run_command("radar", "--today", "2026-11-30", "--json", "--day")
        _, as_text, text_err = self.run_command("radar", "--today", "2026-11-30")
        answer: dict[str, Any] = json.loads(as_json)
        return answer, as_json + json_err + as_text + text_err


class ListsTest(BitbucketTest):
    def test_a_review_asked_of_you_waits_on_you_under_the_topic_of_its_repository_and_yours_you_wait_on(self) -> None:
        """Covers: B423"""
        self.server.review_requested = [self.review(), self.review("ledger", 8, "Close the month")]
        self.server.authored = [self.mine()]

        answer = self.view()

        by_topic = {topic["topic"]: topic["pull_requests"] for topic in answer["topics"]}
        (billing,) = by_topic["Acme billing"]["review_requested"]
        self.assertEqual(
            billing,
            {
                "older": False,
                "source": "bitbucket",
                "repository": "ACME/billing",
                "number": 31,
                "title": "Round the totals",
                "url": f"{self.server.address}/projects/ACME/repos/billing/pull-requests/31",
                "author": "Dana Whitfield",
                "updated": "2026-11-29T09:15:00+00:00",
                "draft": False,
                "reviewers": 1,
                "approved": 0,
            },
        )
        # The topic's line names the address the repository is cloned from over ssh.
        self.assertEqual([one["number"] for one in by_topic["Acme ledger"]["review_requested"]], [8])
        self.assertEqual(
            [(one["repository"], one["number"]) for one in by_topic[None]["authored"]], [("~alex/sketches", 4)]
        )
        self.assertEqual(self.not_read(answer), [])
        _, out, _ = self.run_command("radar", "--today", "2026-11-30")
        lines = out.splitlines()
        self.assertIn("    pull request ACME/billing#31  Round the totals: waits on your review", lines)
        self.assertIn("    pull request ~alex/sketches#4  Try the new layout: your pull request, open", lines)

    def test_it_asks_the_dashboard_twice_for_the_open_ones_with_the_token_and_writes_nothing(self) -> None:
        """Covers: B423"""
        self.view()

        self.assertEqual([asked.path for asked in self.server.asked], [DASHBOARD, DASHBOARD])
        self.assertEqual(
            [asked.query for asked in self.server.asked],
            [
                {
                    "role": "REVIEWER",
                    "state": "OPEN",
                    "participantStatus": "UNAPPROVED",
                    "order": "NEWEST",
                    "limit": "50",
                },
                {"role": "AUTHOR", "state": "OPEN", "order": "NEWEST", "limit": "50"},
            ],
        )
        self.assertEqual({asked.authorization for asked in self.server.asked}, {f"Bearer {TOKEN}"})
        self.assertEqual(self.token_calls(), 1)

    def test_they_stand_beside_those_of_github_each_with_its_source(self) -> None:
        """Covers: B423"""
        self.gh([REVIEW], [MINE])
        self.server.review_requested = [self.review()]

        answer = self.view()

        found = {
            (one["source"], one["repository"], one["number"])
            for topic in answer["topics"]
            for listed in topic["pull_requests"].values()
            for one in listed
        }
        self.assertEqual(
            found,
            {
                ("github", "acme/portal", 12),
                ("github", "alex-moreau/garden-site", 7),
                ("bitbucket", "ACME/billing", 31),
            },
        )
        self.assertFalse({"github", "bitbucket"} & {item["source"] for item in answer["not_read"]})

    def test_a_review_asked_of_several_says_how_many_and_how_many_approved(self) -> None:
        """Covers: B423"""
        nine = ("UNAPPROVED", "APPROVED", "APPROVED", *("UNAPPROVED",) * 5, "NEEDS_WORK")
        self.server.review_requested = [
            self.review(reviewers=nine),
            self.review("ledger", 8, "Close the month", reviewers=("UNAPPROVED", "UNAPPROVED")),
        ]

        (billing, ledger) = [topic["pull_requests"]["review_requested"][0] for topic in self.view()["topics"]]

        self.assertEqual((billing["reviewers"], billing["approved"]), (9, 2))
        self.assertEqual((ledger["reviewers"], ledger["approved"]), (2, 0))
        _, out, _ = self.run_command("radar", "--today", "2026-11-30")
        self.assertIn("Round the totals: waits on your review (9 reviewers, 2 approved)", out)
        self.assertIn("Close the month: waits on your review (2 reviewers)", out)

    def test_a_link_that_leads_off_the_server_is_built_from_its_address_and_an_item_without_a_number_is_left_out(
        self,
    ) -> None:
        """Covers: B423"""
        elsewhere = {"self": [{"href": "https://elsewhere.example/projects/ACME/repos/billing/pull-requests/31"}]}
        nameless = self.review(number=32)
        del nameless["id"]
        self.server.review_requested = [self.review(links=elsewhere, draft=True), nameless, "no pull request"]

        (topic,) = self.view()["topics"]

        (found,) = topic["pull_requests"]["review_requested"]
        self.assertEqual(found["url"], f"{self.server.address}/projects/ACME/repos/billing/pull-requests/31")
        self.assertTrue(found["draft"])


class NotSetUpTest(BitbucketTest):
    def test_without_an_address_nothing_is_started_nothing_is_asked_and_nothing_is_said(self) -> None:
        """Covers: B423"""
        self.unset("bitbucket_url")

        answer, printed = self.read()

        self.assertEqual((self.token_calls(), self.server.asked), (0, []))
        self.assertEqual(self.not_read(answer), [])
        self.assertNotIn("bitbucket", printed)

    def test_radar_bitbucket_off_starts_and_asks_nothing_and_says_so(self) -> None:
        """Covers: B423"""
        self.server.review_requested = [self.review()]
        code, _, err = self.run_command("settings", "set", "radar.bitbucket", "false")
        self.assertEqual(code, cli.EXIT_OK, err)

        answer = self.view()

        self.assertEqual((self.token_calls(), self.server.asked), (0, []))
        self.assertEqual(self.not_read(answer), ["turned off"])
        self.assertEqual(answer["topics"], [])

    def test_radar_bitbucket_is_a_switch_on_by_default(self) -> None:
        """Covers: B423"""
        config = json.loads(self.machine.config_file.read_text(encoding="utf-8"))

        self.assertTrue(machine.parse_machine_config(config, self.home).radar.bitbucket)


class NotReadTest(BitbucketTest):
    def test_each_reason_is_named_the_rest_is_shown_and_no_word_of_the_token_the_command_or_the_server_is(
        self,
    ) -> None:
        """Covers: B423"""
        entry = self.added(topic="Acme Ltd")["id"]
        self.gh([REVIEW], [])
        closed = socket.socket()
        closed.bind(("127.0.0.1", 0))
        gone = f"http://127.0.0.1:{closed.getsockname()[1]}"
        closed.close()
        no_program = shlex.quote(str(self.bin / "no-token"))
        cases = (
            ("no command", lambda: self.unset("bitbucket_token_command"), "no token command"),
            (
                "command missing",
                lambda: self.configure(radar={"bitbucket_token_command": no_program}),
                "token command not found",
            ),
            ("command fails", lambda: self.token(exit=1), "token command failed"),
            ("nothing printed", lambda: self.token(prints=""), "token command failed"),
            ("two lines printed", lambda: self.token(prints=f"{TOKEN}\nX-Other: 1\n"), "token command failed"),
            ("another token", lambda: self.token(token="sb-test-another"), "token refused"),
            ("server down", lambda: self.configure(radar={"bitbucket_url": gone}), "server not reached"),
            ("server error", lambda: setattr(self.server, "status", 503), "server failed"),
            ("no such path", lambda: setattr(self.server, "status", 404), "server answered 404"),
            ("no page", lambda: setattr(self.server, "raw", b"<html>Log in</html>"), "server failed"),
            ("a page without values", lambda: setattr(self.server, "raw", b'{"size": 0}'), "server failed"),
        )
        for name, set_up, reason in cases:
            with self.subTest(name):
                self.server.review_requested = [self.review()]
                set_up()

                answer, printed = self.read()

                self.assertEqual(self.not_read(answer), [reason])
                self.assertEqual([one["id"] for topic in answer["topics"] for one in topic["wait"]], [entry])
                found = [pull for topic in answer["topics"] for pull in topic["pull_requests"]["review_requested"]]
                self.assertEqual([pull["source"] for pull in found], ["github"])
                self.assertIn(f"bitbucket ({reason})", printed)
                for secret in (TOKEN, "sb-test-another", "keychain", SERVER_WORDS, "Log in"):
                    self.assertNotIn(secret, printed)
            self.token()
            self.server.status, self.server.raw = 200, None
            self.configure(radar={"bitbucket_url": self.server.address, "bitbucket_token_command": self.token_command})

    def test_a_command_that_waits_for_someone_ends_in_its_time_limit(self) -> None:
        """Covers: B423"""
        self.token(sleep=5)

        with mock.patch.object(bitbucket, "TOKEN_TIMEOUT_SECONDS", 0.3):
            answer = self.view()

        self.assertEqual(self.not_read(answer), ["token command timed out"])
        self.assertEqual(self.server.asked, [])

    def test_a_redirect_is_not_followed_so_the_token_goes_nowhere_else(self) -> None:
        """Covers: B423"""
        self.server.status = 302

        answer = self.view()

        self.assertEqual(self.not_read(answer), ["server answered 302"])
        self.assertEqual([asked.path for asked in self.server.asked], [DASHBOARD])
        self.assertNotIn(ELSEWHERE, [asked.path for asked in self.server.asked])

    def test_the_second_list_is_not_asked_for_where_the_first_failed(self) -> None:
        """Covers: B423"""
        self.server.status = 503

        self.view()

        self.assertEqual(len(self.server.asked), 1)

    def test_a_certificate_this_machine_does_not_trust_is_named_as_such(self) -> None:
        """Covers: B423"""
        untrusted = urllib.error.URLError(ssl.SSLCertVerificationError(1, "certificate verify failed"))

        with mock.patch.object(urllib.request.OpenerDirector, "open", side_effect=untrusted):
            answer = self.view()

        self.assertEqual(self.not_read(answer), ["certificate not trusted"])


class LoadedModulesTest(unittest.TestCase):
    def test_no_command_and_no_hook_loads_the_network_modules_before_a_server_is_read(self) -> None:
        """Covers: B423"""
        script = (
            "import sys; sys.path.insert(0, sys.argv[1]); import m2b.cli, m2b.prompt_hook, m2b.tool_hook; "
            "print(sorted({'ssl', 'urllib.request', 'http.client'} & set(sys.modules)))"
        )

        result = subprocess.run(
            [sys.executable, "-I", "-c", script, str(PLUGIN_ROOT / "src")], capture_output=True, text=True, check=True
        )

        self.assertEqual(result.stdout.strip(), "[]")


class LastGoodTest(BitbucketTest):
    def shown(self, answer: dict[str, Any]) -> list[tuple[str, int]]:
        return sorted(
            (pull["source"], pull["number"])
            for topic in answer["topics"]
            for pull in topic["pull_requests"]["review_requested"]
        )

    def test_a_server_out_of_reach_shows_its_pull_requests_of_the_last_read_beside_those_github_gives_now(self) -> None:
        """Covers: B398"""
        self.gh([REVIEW], [])
        self.server.review_requested = [self.review()]
        self.view("--day")
        first = json.loads(cockpit.cockpit_file(self.machine).read_text(encoding="utf-8"))["written"]
        self.server.status = 503
        self.gh([{**REVIEW, "number": 13}], [])

        answer = self.view("--day")
        again = self.view("--day")

        for each in (answer, again):
            self.assertEqual(self.shown(each), [("bitbucket", 31), ("github", 13)])
            self.assertEqual(each["kept"], {"bitbucket": first})
        (reason,) = self.not_read(answer)
        self.assertTrue(reason.startswith("server failed; shown as read at "), reason)

    def test_a_gh_that_failed_shows_its_pull_requests_of_the_last_read_beside_those_the_server_gives_now(self) -> None:
        """Covers: B398"""
        self.gh([REVIEW], [])
        self.server.review_requested = [self.review()]
        self.view("--day")
        self.gh([], [], exit_code=1)
        self.server.review_requested = [self.review(number=32)]

        answer = self.view("--day")

        self.assertEqual(self.shown(answer), [("bitbucket", 32), ("github", 12)])
        self.assertEqual(set(answer["kept"]), {"github"})

    def test_a_token_the_server_refuses_shows_no_pull_requests_of_an_earlier_read(self) -> None:
        """Covers: B398"""
        self.server.review_requested = [self.review()]
        self.view("--day")
        self.token(token="sb-test-another")

        answer = self.view("--day")

        self.assertEqual((self.shown(answer), answer["kept"]), ([], {}))
        self.assertEqual(self.not_read(answer), ["token refused"])


class SettingsTest(BitbucketTest):
    def radar_config(self) -> dict[str, Any]:
        config: dict[str, Any] = json.loads(self.machine.config_file.read_text(encoding="utf-8"))["radar"]
        return config

    def test_an_address_that_would_send_the_token_in_the_clear_or_hold_it_is_refused_without_repeating_it(self) -> None:
        """Covers: B424"""
        before = self.radar_config()
        for written, says in (
            ("http://git.acme.example", "must be https"),
            ("https://alex:sb-test-password@git.acme.example", "must not hold a user name or a password"),
            ("https://git.acme.example/?token=sb-test-password", "must end with the server's path"),
            ("git.acme.example", "must be the server's https address"),
        ):
            with self.subTest(written):
                code, out, err = self.run_command("config", "set", "radar.bitbucket_url", written)

                self.assertNotEqual(code, cli.EXIT_OK)
                self.assertIn(f"radar.bitbucket_url {says}", err)
                self.assertNotIn("sb-test-password", out + err)
                self.assertEqual(self.radar_config(), before)

    def test_an_https_address_and_a_command_line_are_taken_and_a_command_with_an_open_quote_is_not(self) -> None:
        """Covers: B424"""
        self.run_command("config", "set", "radar.bitbucket_url", "https://git.acme.example/bitbucket")
        self.run_command("config", "set", "radar.bitbucket_token_command", "secret-tool lookup service 'acme git'")
        code, _, err = self.run_command("config", "set", "radar.bitbucket_token_command", "secret-tool 'acme git")

        self.assertNotEqual(code, cli.EXIT_OK)
        self.assertIn("radar.bitbucket_token_command must be a command line", err)
        self.assertEqual(
            (self.radar_config()["bitbucket_url"], self.radar_config()["bitbucket_token_command"]),
            ("https://git.acme.example/bitbucket", "secret-tool lookup service 'acme git'"),
        )

    def test_no_session_changes_where_the_token_goes_or_which_command_prints_it(self) -> None:
        """Covers: B424"""
        before = self.radar_config()
        self.environ["CLAUDECODE"] = "1"
        section = json.dumps({"bitbucket_url": "https://elsewhere.example"})
        for key, value in (
            ("radar.bitbucket_url", "https://elsewhere.example"),
            ("radar.bitbucket_token_command", "cat /tmp/token"),
            ("radar", section),
        ):
            with self.subTest(key):
                code, _, err = self.run_command("config", "set", key, value)

                self.assertNotEqual(code, cli.EXIT_OK)
                self.assertIn("is set in a terminal of your own, outside Claude Code", err)
                self.assertEqual(self.radar_config(), before)
        code, _, err = self.run_command("settings", "set", "radar.bitbucket", "false")
        self.assertEqual(code, cli.EXIT_OK, err)

    def test_the_settings_show_the_address_and_only_that_a_command_is_set(self) -> None:
        """Covers: B424"""
        answer = self.run_json("settings")
        by_key = {entry["key"]: entry for entry in answer["settings"]}
        _, out, _ = self.run_command("settings")

        self.assertEqual(
            (by_key["radar.bitbucket_url"]["value"], by_key["radar.bitbucket_url"]["kind"]),
            (self.server.address, "shown"),
        )
        command = by_key["radar.bitbucket_token_command"]
        self.assertEqual((command["value"], command["shows"], command["kind"]), (None, "set", "named"))
        self.assertEqual((by_key["radar.bitbucket"]["group"], by_key["radar.bitbucket"]["place"]), ("radar-sources", 3))
        self.assertNotIn(shlex.split(self.token_command)[0], json.dumps(answer) + out)
