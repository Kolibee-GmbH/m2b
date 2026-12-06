"""Validates the marketplace and the plugin with ``claude plugin validate --strict --json``.

Under ``--strict`` every warning fails the validation, and one warning is there on purpose:
claude.ai refuses a plugin with files in its ``bin/`` folder. m2b keeps its programs there because
Claude Code puts a plugin's ``bin/`` on the PATH of its skills, so ``m2b`` runs by name in every
skill; m2b is installed in Claude Code, not on claude.ai. That warning alone is let through.
Any other warning, any error, and an answer that is no report fail the check.
"""

from __future__ import annotations

import json
import subprocess
import sys
from collections.abc import Mapping, Sequence
from typing import Any

from repo_tools import REPO_ROOT

TARGETS = (".", "plugins/m2b")
ALLOWED_WARNING_PATH = "bin"
ALLOWED_WARNING_START = "claude.ai refuses a plugin with files in its bin/ folder"


def _findings(entry: Mapping[str, Any], kind: str) -> list[Any]:
    found = entry.get(kind) or []
    return list(found) if isinstance(found, list) else [found]


def _text(finding: Any) -> tuple[str, str]:
    """The path and the message of a finding; a finding that is only a string has no path."""
    if isinstance(finding, Mapping):
        return str(finding.get("path") or ""), str(finding.get("message") or finding)
    return "", str(finding)


def is_allowed(finding: Any) -> bool:
    path, message = _text(finding)
    return path == ALLOWED_WARNING_PATH and message.startswith(ALLOWED_WARNING_START)


def problems(report: Mapping[str, Any]) -> list[str]:
    """Every error and every warning but the allowed one, as ``<file>: <path>: <message>`` lines."""
    entries = [report.get("manifest") or {}, *(report.get("contents") or [])]
    lines: list[str] = []
    allowed_seen = False
    for entry in entries:
        if not isinstance(entry, Mapping):
            continue
        where = str(entry.get("file") or report.get("target") or "")
        for kind in ("errors", "warnings"):
            for finding in _findings(entry, kind):
                if kind == "warnings" and is_allowed(finding):
                    allowed_seen = True
                    continue
                path, message = _text(finding)
                lines.append(f"{where}: {kind[:-1]}: {path + ': ' if path else ''}{message}")
    if not lines and report.get("success") is False and not allowed_seen:
        lines.append(f"{report.get('target', '')}: validation failed without naming an error or a warning")
    return lines


def check(target: str, claude: str = "claude") -> list[str]:
    # The exit code says nothing here: under --strict the allowed warning alone makes it 1.
    result = subprocess.run(
        [claude, "plugin", "validate", "--strict", "--json", target],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
        check=False,
    )
    try:
        report = json.loads(result.stdout)
    except json.JSONDecodeError:
        output = (result.stdout + result.stderr).strip()
        return [f"{target}: claude plugin validate gave no JSON report (exit {result.returncode}): {output}"]
    if not isinstance(report, Mapping):
        return [f"{target}: claude plugin validate gave a report that is no JSON object"]
    return problems(report)


def main(argv: Sequence[str] | None = None, claude: str = "claude") -> int:
    targets = list(argv if argv is not None else sys.argv[1:]) or list(TARGETS)
    failed = False
    for target in targets:
        found = check(target, claude)
        for line in found:
            print(line)
        if found:
            failed = True
        else:
            print(f"{target}: valid")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
