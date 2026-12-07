"""The fenced sweep run: a headless Claude Code session that reads the owner's sources into the radar.

m2b starts it with ``claude -p /m2b:radar sweep`` from a folder of its own, never in a conversation
where mails are drafted: in a fresh transcript a mail the owner sent is his words, whoever drafted
it, while a session that drafted it holds the words first in Claude's own answer, and the quote
check refuses them there.

Its fence is not the curation run's, which loads no user settings and no MCP server: a sweep reads
mail and chat through the connectors of the person's account, and those come only with the user's
settings. What holds it instead:

- ``--tools`` leaves six built-in tools: Skill, Bash, Read, Glob, Grep and ToolSearch, which loads
  a connector's tools when Claude Code defers them. Measured with Claude Code 2.1.337 on 2026-12-07:
  the connectors' tools stay, and the session has no subagent, no message to another session, no
  Write, no Edit and no WebFetch, the curation run having measured on 2026-11-12 that a subagent and
  a message to another session ran without asking.
- ``--permission-mode dontAsk --permission-prompts none`` and an allow list of the sweep's own
  (``Skill``, ``Bash(m2b radar *)``, the radar tool, Read, Glob, Grep) and the tools each source names
  on its line ``Tools:`` where that line was not refused. Every other tool asks, and what asks is
  denied: the connectors' sending tools are in the session and cannot run (measured on the same day
  with a draft).
- Read, Glob and Grep take no path, as a source may lie in files anywhere. That includes the folder
  ``tool-results`` Claude Code keeps beside the run's transcript: it moves a result too long for the
  conversation there and points the model to it, and a long mail with its quoted history is such a
  result. A deny on Claude Code's folder, as the curation run has, would leave those mails unread.
  What a sweep reads it cannot send anywhere: it has no tool that writes, sends or starts another
  agent, and an entry it adds must stand on words that stand in its session.

The transcript is kept, because the radar tool's quote check reads it; ``CLAUDE.md`` and Claude Code's
memory stay out (``FENCE_ENVIRONMENT``). The run is marked with ``M2B_RADAR_SWEEP_RUN``, which gives it
the radar tool whatever ``radar.add`` says, filling the radar being what it is for. The mark alone
does not: the call is also checked to come from a session that worked only in m2b's folder for
sweeps (``is_sweep_session``), so a session that sets the mark in its own shell gains nothing.
"""

from __future__ import annotations

import os
from collections.abc import Mapping, Sequence
from pathlib import Path

from m2b.curate.model import FENCE_ENVIRONMENT
from m2b.paths import MachinePaths
from m2b.radar.sources import Source

SWEEP_RUN_VARIABLE = "M2B_RADAR_SWEEP_RUN"
SWEEP_PROMPT = "/m2b:radar sweep"
SWEEP_FOLDER = "radar-sweep"
BUILT_IN_TOOLS = ("Skill", "Bash", "Read", "Glob", "Grep", "ToolSearch")
RADAR_TOOL = "mcp__m2b__radar"
SWEEP_RULES = ("Skill", "Bash(m2b radar *)", RADAR_TOOL, "Read", "Glob", "Grep")


def sweep_folder(machine: MachinePaths) -> Path:
    """The folder every sweep run works in, m2b's own, under its state."""
    return machine.state_dir / SWEEP_FOLDER


def sweep_command(
    executable: str,
    plugin_dir: Path,
    sources: Sequence[Source],
    model: str,
    max_turns: int,
    max_budget_usd: float | None,
) -> list[str]:
    command = [executable, "-p", SWEEP_PROMPT, "--model", model, "--max-turns", str(max_turns)]
    if max_budget_usd is not None:
        command += ["--max-budget-usd", f"{max_budget_usd:g}"]
    command += ["--plugin-dir", str(plugin_dir), "--tools", ",".join(BUILT_IN_TOOLS)]
    command += ["--permission-mode", "dontAsk", "--permission-prompts", "none"]
    command += ["--allowedTools", *allowed_tools(sources)]
    return [*command, "--output-format", "stream-json", "--verbose"]


def allowed_tools(sources: Sequence[Source]) -> list[str]:
    """The sweep's own rules, then each tool a source not refused names, each once."""
    tools = [tool for source in sources if source.refused is None for tool in source.tools]
    return list(dict.fromkeys([*SWEEP_RULES, *tools]))


def sweep_environment(environ: Mapping[str, str]) -> dict[str, str]:
    return {**environ, **FENCE_ENVIRONMENT, SWEEP_RUN_VARIABLE: "1"}


def is_sweep_session(environ: Mapping[str, str], folders: Sequence[str], machine: MachinePaths) -> bool:
    """Whether a call comes from a sweep run: marked, and its session worked only in m2b's folder for sweeps."""
    if environ.get(SWEEP_RUN_VARIABLE) != "1" or not folders:
        return False
    own = os.path.realpath(sweep_folder(machine))
    return all(os.path.realpath(folder) == own for folder in folders)
