"""The hidden terminal that types keys into a command and records what it draws."""

from __future__ import annotations

import tempfile
import time
import unittest
from pathlib import Path

from repo_tools import terminal

SHELL = {"PATH": "/usr/bin:/bin"}


class RecordTimedTest(unittest.TestCase):
    def test_a_wait_ends_as_soon_as_what_it_waits_for_is_drawn_and_every_chunk_has_its_time(self) -> None:
        command = ["sh", "-c", "printf 'one\\n'; read answer; printf 'two\\n'; sleep 5"]
        waits = [terminal.Wait(30, "go\r", until=b"one"), terminal.Wait(30, until=b"two")]

        recording = terminal.record_timed(command, Path("/"), {"PATH": "/usr/bin:/bin"}, 10, 40, waits)

        self.assertIn(b"two", b"".join(drawn for _, drawn in recording.chunks))
        self.assertEqual(len(recording.typed_at), 2)
        self.assertLess(recording.typed_at[1], 10)
        times = [at for at, _ in recording.chunks]
        self.assertEqual(times, sorted(times))
        self.assertLessEqual(times[-1], recording.typed_at[1])

    def test_a_wait_finds_a_prompt_behind_the_escape_sequence_a_shell_draws_before_it(self) -> None:
        command = ["sh", "-c", "printf 'done\\n\\033[?2004h$ '; sleep 5"]

        recording = terminal.record_timed(
            command, Path("/"), {"PATH": "/usr/bin:/bin"}, 10, 40, [terminal.Wait(3, until=b"\n$ ")]
        )

        self.assertEqual(len(recording.typed_at), 1)

    def test_a_wait_that_never_sees_what_it_waits_for_fails(self) -> None:
        command = ["sh", "-c", "printf 'one\\n'; sleep 5"]

        with self.assertRaisesRegex(terminal.TerminalError, "did not draw b'two' within 0.5 seconds"):
            terminal.record_timed(
                command, Path("/"), {"PATH": "/usr/bin:/bin"}, 10, 40, [terminal.Wait(0.5, until=b"two")]
            )

    def test_a_wait_ends_when_its_sign_outside_the_screen_comes(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            sign = Path(folder) / "ended"
            command = ["sh", "-c", f"read answer; touch {sign}; sleep 5"]
            waits = [terminal.Wait(0.3, "go\r"), terminal.Wait(30, done=sign.exists)]

            recording = terminal.record_timed(command, Path("/"), SHELL, 10, 40, waits)

        self.assertEqual(len(recording.typed_at), 2)
        self.assertLess(recording.typed_at[1], 10)

    def test_a_wait_whose_sign_never_comes_fails_and_names_the_sign(self) -> None:
        command = ["sh", "-c", "sleep 5"]

        with self.assertRaisesRegex(terminal.TerminalError, "no end of turn 1 within 0.5 seconds"):
            terminal.record_timed(
                command, Path("/"), SHELL, 10, 40, [terminal.Wait(0.5, done=lambda: False, waits_for="end of turn 1")]
            )

    def test_a_reply_is_typed_once_its_text_is_drawn_while_the_wait_goes_on(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            sign = Path(folder) / "answered"
            command = [
                "sh",
                "-c",
                # Written aside and moved, so the sign exists only once it holds the answer.
                f"printf 'Do you want to proceed?\\n'; read answer; echo \"$answer\" > {sign}.part; "
                f"mv {sign}.part {sign}; sleep 5",
            ]
            replies = [terminal.Reply(b"Do you want to proceed?", "yes\r")]

            recording = terminal.record_timed(
                command, Path("/"), SHELL, 10, 40, [terminal.Wait(30, done=sign.exists)], replies
            )

            self.assertEqual(sign.read_text().strip(), "yes")
        self.assertEqual(recording.replied, (b"Do you want to proceed?",))
        self.assertEqual(len(recording.typed_at), 1)

    def test_a_reply_finds_its_text_where_the_command_moves_the_cursor_in_place_of_a_space(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            sign = Path(folder) / "answered"
            command = ["sh", "-c", f"printf 'Do\\033[1Cyou\\033[1Cproceed?\\n'; read answer; touch {sign}; sleep 5"]

            recording = terminal.record_timed(
                command,
                Path("/"),
                SHELL,
                10,
                40,
                [terminal.Wait(30, done=sign.exists)],
                [terminal.Reply(b"Do you proceed?", "\r")],
            )

        self.assertEqual(recording.replied, (b"Do you proceed?",))

    def test_a_reply_is_typed_once_though_its_text_comes_again(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            sign = Path(folder) / "second"
            command = [
                "sh",
                "-c",
                f"printf 'Proceed?\\n'; read one; printf 'Proceed?\\n'; read two; touch {sign}; sleep 5",
            ]

            recording = terminal.record_timed(
                command, Path("/"), SHELL, 10, 40, [terminal.Wait(1.5)], [terminal.Reply(b"Proceed?", "\r")]
            )

            self.assertFalse(sign.exists())
        self.assertEqual(recording.replied, (b"Proceed?",))

    def test_a_reply_waits_its_seconds_after_the_text_before_it_types(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            sign = Path(folder) / "answered"
            command = ["sh", "-c", f"printf 'Proceed?\\n'; read answer; touch {sign}; sleep 5"]
            started = time.monotonic()

            terminal.record_timed(
                command,
                Path("/"),
                SHELL,
                10,
                40,
                [terminal.Wait(30, done=sign.exists)],
                [terminal.Reply(b"Proceed?", "\r", 0.5)],
            )

        self.assertGreaterEqual(time.monotonic() - started, 0.5)

    def test_a_reply_whose_text_never_comes_is_not_typed(self) -> None:
        command = ["sh", "-c", "printf 'nothing to answer\\n'; sleep 5"]

        recording = terminal.record_timed(
            command, Path("/"), SHELL, 10, 40, [terminal.Wait(0.5)], [terminal.Reply(b"Proceed?", "\r")]
        )

        self.assertEqual(recording.replied, ())

    def test_the_text_of_a_recording_has_no_escape_sequences(self) -> None:
        recording = terminal.Recording(((0.0, b"\x1b[1mbold\x1b[0m "), (0.1, b"plain")), ())

        self.assertEqual(recording.text(), "bold plain")


if __name__ == "__main__":
    unittest.main()
