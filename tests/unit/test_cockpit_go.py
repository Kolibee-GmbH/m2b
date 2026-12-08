"""``cockpit.folder`` and ``m2b cockpit go``: the jump to the session in the owner's Cockpit folder, through herdr."""

from __future__ import annotations

import json
import shutil
from pathlib import Path
from typing import Any

from m2b import cli, cockpit_go
from m2b.config import machine
from test_commands import CommandTest

IN_HERDR = {"HERDR_PANE_ID": "w9:p1", "HERDR_SOCKET_PATH": "/tmp/sb-test-herdr.sock"}


class CockpitGoTest(CommandTest):
    def setUp(self) -> None:
        super().setUp()
        self.folder = Path(self._temp.name) / "cockpit"
        self.folder.mkdir()
        self.herdr_state = Path(self._temp.name) / "herdr.json"
        self.herdr({"panes": []})
        self.set_up(cockpit={"folder": str(self.folder)})
        config = json.loads(self.machine.config_file.read_text(encoding="utf-8"))
        config["executables"]["herdr"] = self.fake_program("herdr", "fake_herdr.py", self.herdr_state)
        self.machine.config_file.write_text(json.dumps(config), encoding="utf-8")
        self.environ.update(IN_HERDR)

    def herdr(self, state: dict[str, Any]) -> None:
        self.herdr_state.write_text(json.dumps(state), encoding="utf-8")

    def calls(self) -> list[list[str]]:
        calls: list[list[str]] = json.loads(self.herdr_state.read_text(encoding="utf-8")).get("calls", [])
        return calls

    def go(self) -> dict[str, Any]:
        answer: dict[str, Any] = self.run_json("cockpit", "go")
        return answer

    def pane(self, pane_id: str, folder: Path, agent: str | None = "claude") -> dict[str, Any]:
        return {
            "pane_id": pane_id,
            "workspace_id": pane_id.split(":")[0],
            "cwd": str(folder),
            "foreground_cwd": str(folder),
            "agent": agent,
        }


class FolderSettingTest(CockpitGoTest):
    def test_the_folder_is_set_with_config_set_and_read_with_a_tilde_as_the_home(self) -> None:
        """Covers: B389"""
        code, _, err = self.run_command("config", "set", "cockpit.folder", "~/Cockpit")

        self.assertEqual(code, cli.EXIT_OK, err)
        config = machine.load_machine_config(self.machine)
        self.assertEqual(config.cockpit.folder, self.machine.home / "Cockpit")

    def test_a_folder_that_is_not_absolute_is_refused(self) -> None:
        """Covers: B389"""
        code, _, err = self.run_command("config", "set", "cockpit.folder", "Cockpit")

        self.assertEqual(code, cli.EXIT_USAGE)
        self.assertIn("cockpit", err)

    def test_the_settings_name_the_folder_and_how_it_is_set(self) -> None:
        """Covers: B389"""
        settings = self.run_json("settings")
        (found,) = [one for one in settings["settings"] if one["key"] == "cockpit.folder"]

        self.assertEqual(found["value"], str(self.folder))
        self.assertIn("m2b config set cockpit.folder", found["change"])


class GoTest(CockpitGoTest):
    def test_a_claude_pane_in_the_folder_is_focused_and_no_second_one_is_made(self) -> None:
        """Covers: B390"""
        self.herdr({"panes": [self.pane("w1:p1", Path(self._temp.name)), self.pane("w2:p1", self.folder)]})

        answer = self.go()

        self.assertEqual((answer["state"], answer["pane"]), (cockpit_go.FOCUSED, "w2:p1"))
        self.assertIn(["agent", "focus", "w2:p1"], self.calls())
        self.assertFalse(any(call[:2] == ["workspace", "create"] for call in self.calls()))

    def test_a_pane_found_by_the_folder_its_program_runs_in_counts_too(self) -> None:
        """Covers: B390"""
        found = {**self.pane("w2:p1", self.folder), "cwd": str(Path(self._temp.name))}
        self.herdr({"panes": [found]})

        self.assertEqual(self.go()["state"], cockpit_go.FOCUSED)

    def test_with_none_a_workspace_is_made_in_the_folder_claude_started_in_it_and_focused(self) -> None:
        """Covers: B390"""
        self.herdr({"panes": [self.pane("w1:p1", self.folder, agent=None)]})

        answer = self.go()

        self.assertEqual((answer["state"], answer["pane"]), (cockpit_go.STARTED, "w2:p1"))
        calls = self.calls()
        self.assertIn(["workspace", "create", "--cwd", str(self.folder), "--label", cockpit_go.LABEL], calls)
        start = ["agent", "start", "cockpit-w2", "--kind", "claude", "--pane", "w2:p1", "--timeout", "20000"]
        self.assertIn(start, calls)
        self.assertEqual(calls[-1], ["agent", "focus", "w2:p1"])

    def test_at_the_trust_question_the_workspace_is_focused_and_the_answer_says_why(self) -> None:
        """Covers: B390"""
        self.herdr({"panes": [], "start": "agent_not_ready"})

        answer = self.go()

        self.assertEqual(answer["state"], cockpit_go.TRUST)
        self.assertIn("trust", answer["message"])
        self.assertEqual(self.calls()[-1], ["workspace", "focus", "w1"])

    def test_a_press_while_the_trust_question_waits_goes_there_says_claude_waits_and_makes_no_second(self) -> None:
        """Covers: B390"""
        self.herdr({"panes": [], "start": "agent_not_ready"})
        self.go()

        answer = self.go()

        # herdr names Claude blocked at the question: the press goes there and says Claude waits.
        self.assertEqual((answer["state"], answer["pane"]), (cockpit_go.FOCUSED, "w1:p1"))
        self.assertIn("waits for your answer", answer["message"])
        creates = [call for call in self.calls() if call[:2] == ["workspace", "create"]]
        self.assertEqual(len(creates), 1)
        self.assertEqual(self.calls()[-1], ["agent", "focus", "w1:p1"])

    def test_a_start_that_failed_closes_the_workspace_it_made(self) -> None:
        """Covers: B390"""
        self.herdr({"panes": [], "start": "failed"})

        answer = self.go()

        self.assertEqual(answer["state"], cockpit_go.FAILED)
        self.assertIn("shell prompt", answer["message"])
        self.assertEqual(self.calls()[-1], ["workspace", "close", "w1"])
        self.assertEqual(json.loads(self.herdr_state.read_text(encoding="utf-8"))["panes"], [])

    def test_the_agent_name_is_one_herdr_takes_and_differs_by_workspace(self) -> None:
        """Covers: B390"""
        self.assertEqual(cockpit_go.agent_name("wJ"), "cockpit-wj")
        self.assertNotEqual(cockpit_go.agent_name("w1"), cockpit_go.agent_name("w2"))
        self.assertLessEqual(len(cockpit_go.agent_name("w" * 60)), 32)

    def test_a_press_while_the_question_holds_the_pane_goes_there_too(self) -> None:
        """Covers: B390"""
        self.herdr({"panes": [], "start": "agent_not_ready"})
        self.go()
        state = json.loads(self.herdr_state.read_text(encoding="utf-8"))
        state["start"] = "busy"
        # The pane is listed without Claude, but herdr still refuses it as busy.
        for key in ("agent", "agent_status", "name"):
            state["panes"][0].pop(key)
        self.herdr_state.write_text(json.dumps(state), encoding="utf-8")

        answer = self.go()

        self.assertEqual((answer["state"], answer["pane"]), (cockpit_go.TRUST, "w1:p1"))
        self.assertEqual(len([call for call in self.calls() if call[:2] == ["workspace", "create"]]), 1)

    def test_once_claude_left_the_kept_pane_a_press_starts_it_there_again(self) -> None:
        """Covers: B390"""
        self.herdr({"panes": [], "start": "agent_not_ready"})
        self.go()
        state = json.loads(self.herdr_state.read_text(encoding="utf-8"))
        state["start"] = "ok"
        # Claude ended at the question, declined: herdr names no agent in the pane, only its shell.
        for key in ("agent", "agent_status", "name"):
            state["panes"][0].pop(key)
        self.herdr_state.write_text(json.dumps(state), encoding="utf-8")

        answer = self.go()

        self.assertEqual((answer["state"], answer["pane"]), (cockpit_go.STARTED, "w1:p1"))
        self.assertEqual(len([call for call in self.calls() if call[:2] == ["workspace", "create"]]), 1)
        self.assertEqual(self.calls()[-1], ["agent", "focus", "w1:p1"])

    def test_a_kept_pane_herdr_no_longer_lists_is_forgotten_and_a_new_one_made(self) -> None:
        """Covers: B390"""
        self.herdr({"panes": [], "start": "agent_not_ready"})
        self.go()
        self.herdr({"panes": [], "start": "ok"})

        answer = self.go()

        self.assertEqual(answer["state"], cockpit_go.STARTED)

    def test_a_state_folder_that_takes_no_lock_ends_with_a_state_too(self) -> None:
        """Covers: B390"""
        shutil.rmtree(self.machine.state_dir, ignore_errors=True)
        self.machine.state_dir.parent.mkdir(parents=True, exist_ok=True)
        self.machine.state_dir.write_text("a file where the folder belongs", encoding="utf-8")

        answer = self.go()

        self.assertEqual(answer["state"], cockpit_go.FAILED)
        self.assertIn(cockpit_go.LOCK_FILE, answer["message"])

    def test_while_another_go_makes_it_this_one_makes_none(self) -> None:
        """Covers: B390"""
        lock = cockpit_go.go_lock(self.machine)
        self.assertTrue(lock.acquire())
        try:
            answer = self.go()
        finally:
            lock.release()

        self.assertEqual(answer["state"], cockpit_go.BUSY)
        self.assertFalse(any(call[:2] == ["workspace", "create"] for call in self.calls()))

    def test_a_herdr_that_does_not_answer_says_why(self) -> None:
        """Covers: B390"""
        self.herdr({"panes": [], "down": True})

        answer = self.go()

        self.assertEqual(answer["state"], cockpit_go.FAILED)
        self.assertIn("could not connect", answer["message"])

    def test_a_herdr_that_cannot_be_started_says_so(self) -> None:
        """Covers: B390"""
        config = json.loads(self.machine.config_file.read_text(encoding="utf-8"))
        config["executables"]["herdr"] = str(Path(self._temp.name) / "no-such-herdr")
        self.machine.config_file.write_text(json.dumps(config), encoding="utf-8")

        answer = self.go()

        self.assertEqual(answer["state"], cockpit_go.FAILED)
        self.assertIn("could not start", answer["message"])


class WhereItCannotGoTest(CockpitGoTest):
    def test_without_a_folder_set_it_says_how_to_set_one_and_runs_no_herdr(self) -> None:
        """Covers: B390"""
        config = json.loads(self.machine.config_file.read_text(encoding="utf-8"))
        del config["cockpit"]
        self.machine.config_file.write_text(json.dumps(config), encoding="utf-8")

        answer = self.go()

        self.assertEqual(answer["state"], cockpit_go.NOT_SET)
        self.assertIn("m2b config set cockpit.folder", answer["message"])
        self.assertEqual(self.calls(), [])

    def test_outside_herdr_it_names_the_folder_and_that_the_jump_needs_herdr(self) -> None:
        """Covers: B390"""
        for name in IN_HERDR:
            del self.environ[name]

        answer = self.go()

        self.assertEqual((answer["state"], answer["folder"]), (cockpit_go.NO_HERDR, str(self.folder)))
        self.assertIn("herdr", answer["message"])
        self.assertEqual(self.calls(), [])

    def test_a_folder_that_is_not_there_is_said_and_nothing_is_made(self) -> None:
        """Covers: B390"""
        self.folder.rmdir()

        answer = self.go()

        self.assertEqual(answer["state"], cockpit_go.FAILED)
        self.assertIn("does not exist", answer["message"])
        self.assertEqual(self.calls(), [])

    def test_without_json_it_says_one_line(self) -> None:
        """Covers: B390"""
        self.herdr({"panes": [self.pane("w2:p1", self.folder)]})

        code, out, _ = self.run_command("cockpit", "go")

        self.assertEqual(code, cli.EXIT_OK)
        self.assertEqual(out.strip().count("\n"), 0)
        self.assertIn("Cockpit", out)


SESSION = "0f6a3c1e-5b7d-4e2a-9c48-1d2e3f4a5b6c"


class SessionGoTest(CockpitGoTest):
    """``m2b cockpit go --session``: to the herdr pane of a session that waits on the owner."""

    def session_file(self, session: str = SESSION, **extra: Any) -> None:
        folder = self.machine.state_dir / "sessions"
        folder.mkdir(parents=True, exist_ok=True)
        record = {"session": session, "folder": str(self.folder), "status": "waiting", "since": "2026-12-08T10:00:00Z"}
        (folder / f"{session}.json").write_text(json.dumps({**record, **extra}), encoding="utf-8")

    def go_to(self, session: str = SESSION) -> dict[str, Any]:
        answer: dict[str, Any] = self.run_json("cockpit", "go", "--session", session)
        return answer

    def test_the_pane_the_session_runs_in_is_focused_and_nothing_is_made(self) -> None:
        """Covers: B404"""
        self.session_file(pane="w3:p2")
        # Two Claude panes in one folder: the jump goes by the session's pane, not by the folder.
        self.herdr({"panes": [self.pane("w2:p1", self.folder), self.pane("w3:p2", self.folder)]})

        answer = self.go_to()

        self.assertEqual((answer["state"], answer["pane"]), (cockpit_go.FOCUSED, "w3:p2"))
        self.assertEqual(self.calls(), [["pane", "list"], ["agent", "focus", "w3:p2"]])
        self.assertIn("Went to the session", answer["message"])

    def test_a_session_whose_pane_herdr_no_longer_lists_says_so(self) -> None:
        """Covers: B404"""
        self.session_file(pane="w3:p2")

        answer = self.go_to()

        self.assertEqual(answer["state"], cockpit_go.FAILED)
        self.assertIn("w3:p2", answer["message"])
        self.assertEqual(self.calls(), [["pane", "list"]])

    def test_a_pane_where_herdr_names_another_session_is_not_gone_to(self) -> None:
        """Covers: B404"""
        self.session_file(pane="w3:p2")
        other = {**self.pane("w3:p2", self.folder), "agent_session": {"kind": "id", "value": "9e8d7c6b-5a49"}}
        self.herdr({"panes": [other]})

        answer = self.go_to()

        self.assertEqual(answer["state"], cockpit_go.FAILED)
        self.assertIn("no longer runs", answer["message"])
        self.assertEqual(self.calls(), [["pane", "list"]])

    def test_a_pane_where_herdr_names_this_session_is_gone_to(self) -> None:
        """Covers: B404"""
        self.session_file(pane="w3:p2")
        this = {**self.pane("w3:p2", self.folder), "agent_session": {"kind": "id", "value": SESSION}}
        self.herdr({"panes": [this]})

        self.assertEqual(self.go_to()["state"], cockpit_go.FOCUSED)

    def test_a_pane_that_is_no_name_of_a_herdr_pane_is_none(self) -> None:
        """Covers: B403, B404"""
        for pane in ("--help", " ", "w3:p2;rm"):
            with self.subTest(pane=pane):
                self.session_file(pane=pane)

                self.assertEqual(self.go_to()["state"], cockpit_go.NO_PANE)
        self.assertEqual(self.calls(), [])

    def test_a_file_that_cannot_be_read_is_said_as_no_file(self) -> None:
        """Covers: B404"""
        folder = self.machine.state_dir / "sessions"
        folder.mkdir(parents=True, exist_ok=True)
        (folder / f"{SESSION}.json").write_text("{not json", encoding="utf-8")

        answer = self.go_to()

        self.assertEqual(answer["state"], cockpit_go.FAILED)
        self.assertIn("no longer waits", answer["message"])

    def test_session_and_via_go_not_together(self) -> None:
        """Covers: B404"""
        code, _, err = self.run_command("cockpit", "go", "--session", SESSION, "--via", "tab")

        self.assertEqual(code, cli.EXIT_USAGE)
        self.assertIn("--via", err)

    def test_a_session_without_a_pane_says_it_does_not_run_in_herdr(self) -> None:
        """Covers: B404"""
        self.session_file()

        answer = self.go_to()

        self.assertEqual(answer["state"], cockpit_go.NO_PANE)
        self.assertIn("herdr", answer["message"])
        self.assertEqual(self.calls(), [])

    def test_a_session_with_no_file_is_said_and_herdr_is_not_asked(self) -> None:
        """Covers: B404"""
        answer = self.go_to()

        self.assertEqual(answer["state"], cockpit_go.FAILED)
        self.assertIn("no longer waits", answer["message"])
        self.assertEqual(self.calls(), [])

    def test_a_session_id_that_is_no_name_of_a_file_is_refused(self) -> None:
        """Covers: B404"""
        answer = self.go_to("../config")

        self.assertEqual(answer["state"], cockpit_go.FAILED)
        self.assertEqual(self.calls(), [])

    def test_outside_herdr_nothing_is_asked(self) -> None:
        """Covers: B404"""
        self.session_file(pane="w3:p2")
        for name in IN_HERDR:
            del self.environ[name]

        answer = self.go_to()

        self.assertEqual(answer["state"], cockpit_go.NO_HERDR)
        self.assertEqual(self.calls(), [])
