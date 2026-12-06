from __future__ import annotations

import contextlib
import io
import json
import os
import sys
import tempfile
import unittest
from collections.abc import Sequence
from pathlib import Path
from typing import Any

from repo_tools import manifest_check

BIN_WARNING = {
    "path": "bin",
    "message": (
        "claude.ai refuses a plugin with files in its bin/ folder, though Claude Code loads it. "
        "To publish there, move the files to another folder and run them by path."
    ),
    "code": None,
}


def report(
    *,
    manifest_warnings: Sequence[Any] = (),
    content_warnings: Sequence[Any] = (),
    errors: Sequence[Any] = (),
    success: bool = True,
) -> dict[str, Any]:
    """A report in the form ``claude plugin validate --strict --json`` gives."""
    return {
        "success": success,
        "strict": True,
        "target": "/repo/plugins/m2b/.claude-plugin/plugin.json",
        "manifest": {
            "file": "/repo/plugins/m2b/.claude-plugin/plugin.json",
            "errors": list(errors),
            "warnings": list(manifest_warnings),
        },
        "contents": [
            {"file": "/repo/plugins/m2b/hooks/hooks.json", "errors": [], "warnings": []},
            {"file": "/repo/plugins/m2b/bin", "errors": [], "warnings": list(content_warnings)},
        ],
    }


class ProblemsTest(unittest.TestCase):
    def test_the_warning_about_bin_alone_passes(self) -> None:
        self.assertEqual(manifest_check.problems(report(content_warnings=[BIN_WARNING], success=False)), [])

    def test_a_clean_report_passes(self) -> None:
        self.assertEqual(manifest_check.problems(report()), [])

    def test_any_other_warning_fails_beside_the_allowed_one(self) -> None:
        other = {"path": "skills/radar", "message": "description is long", "code": None}

        found = manifest_check.problems(report(content_warnings=[BIN_WARNING, other], success=False))

        self.assertEqual(len(found), 1)
        self.assertIn("skills/radar: description is long", found[0])
        self.assertIn("warning", found[0])

    def test_the_same_message_on_another_path_fails(self) -> None:
        elsewhere = dict(BIN_WARNING, path="scripts")

        self.assertEqual(len(manifest_check.problems(report(content_warnings=[elsewhere], success=False))), 1)

    def test_an_error_fails_even_where_the_bin_warning_stands(self) -> None:
        found = manifest_check.problems(
            report(
                errors=[{"path": "engines", "message": "unknown key", "code": None}],
                content_warnings=[BIN_WARNING],
                success=False,
            )
        )

        self.assertEqual(len(found), 1)
        self.assertIn("error: engines: unknown key", found[0])

    def test_a_warning_given_as_text_fails(self) -> None:
        self.assertEqual(len(manifest_check.problems(report(manifest_warnings=["no license"], success=False))), 1)

    def test_a_failure_that_names_nothing_fails(self) -> None:
        self.assertEqual(len(manifest_check.problems(report(success=False))), 1)


class MainTest(unittest.TestCase):
    def run_with_claude_printing(self, stdout: str) -> tuple[int, str]:
        with tempfile.TemporaryDirectory(prefix="sb-test-") as folder:
            fake = Path(folder) / "claude"
            fake.write_text(f"#!{sys.executable}\nimport sys\nsys.stdout.write({stdout!r})\nsys.exit(1)\n")
            os.chmod(fake, 0o755)
            output = io.StringIO()
            with contextlib.redirect_stdout(output):
                code = manifest_check.main(["plugins/m2b"], claude=str(fake))
        return code, output.getvalue()

    def test_the_exit_code_of_validate_does_not_decide(self) -> None:
        code, output = self.run_with_claude_printing(json.dumps(report(content_warnings=[BIN_WARNING], success=False)))

        self.assertEqual(code, 0)
        self.assertIn("plugins/m2b: valid", output)

    def test_an_answer_that_is_no_report_fails(self) -> None:
        code, output = self.run_with_claude_printing("error: unknown option '--json'\n")

        self.assertEqual(code, 1)
        self.assertIn("no JSON report", output)
        self.assertIn("unknown option", output)


if __name__ == "__main__":
    unittest.main()
