"""The fenced sweep run: a headless Claude Code session that reads the owner's sources into the radar.

m2b starts it with ``claude -p /m2b:radar sweep`` from a folder of its own, never in a conversation
where mails are drafted: in a fresh transcript a mail the owner sent is his words, whoever drafted
it, while a session that drafted it holds the words first in Claude's own answer, and the quote
check refuses them there.

Its fence:

- ``--setting-sources project`` loads no settings of the user's own: their allow rules, which Claude
  Code would add to the run's allow list (a rule for ``curl`` would let a planted mail send what the
  run read), their plugins with their skills and their MCP servers stay out. The connectors of the
  person's claude.ai account come all the same (measured with Claude Code 2.1.337 on 2026-12-07);
  unlike the curation run, the sweep passes no ``--strict-mcp-config``, which would keep them out.
  m2b's folder for sweeps holds no settings of its own.
- ``--tools`` leaves six built-in tools: Skill, Bash, Read, Glob, Grep and ToolSearch, which loads
  a connector's tools when Claude Code defers them. Measured with Claude Code 2.1.337 on 2026-12-07:
  the connectors' tools stay, and the session has no subagent, no message to another session, no
  Write, no Edit and no WebFetch, the curation run having measured on 2026-11-12 that a subagent and
  a message to another session ran without asking.
- ``--permission-mode dontAsk --permission-prompts none`` and an allow list of the sweep's own (its
  skill, the ``m2b radar`` commands it runs, the radar tool, Read, Glob, Grep) and the tools each source
  names on its line ``Tools:`` where that line was not refused. The skill's own ``allowed-tools`` lets
  it run every ``m2b radar`` command, so the commands that write (``add``, ``edit``, ``reopen``,
  ``close``, ``sweep --run``) refuse themselves where the run's mark is set: the sweep adds only
  through the tool, with its quote check and its limit per session. Every other tool asks, and what asks is
  denied: the connectors' sending tools are in the session and cannot run (measured on the same day
  with a draft).
- Read, Glob and Grep take no path, as a source may lie in files anywhere. That includes the folder
  ``tool-results`` Claude Code keeps beside the run's transcript: it moves a result too long for the
  conversation there and points the model to it, and a long mail with its quoted history is such a
  result. A deny on Claude Code's folder, as the curation run has, would leave those mails unread.
  What a sweep reads it cannot send anywhere: it has no tool that writes, sends or starts another
  agent, and an entry it adds must stand on words that stand in its session.

The transcript is kept while the run lives, because the radar tool's quote check reads it; ``CLAUDE.md``
and Claude Code's memory stay out (``FENCE_ENVIRONMENT``). It lies where Claude Code keeps the
transcripts of a folder (``transcripts_folder``), with the mails and chats the run read in it and in
the session's folder of ``tool-results`` beside it. After a run that ended well the driver removes
both (``remove_transcript``); a failed run's stay for ``KEEP_FAILED_DAYS``, to see what went wrong,
and the next start removes them (``remove_old_transcripts``). ``radar.keep_sweep_transcripts`` keeps
them all. Every reader of sessions leaves a run out: the reading of sessions and the worklog drop a
headless transcript whole, and the radar's sessions drop one that worked in the folder for sweeps.

The run is marked with ``M2B_RADAR_SWEEP_RUN``, which gives it the radar tool whatever ``radar.add``
says, filling the radar being what it is for. The mark alone does not: the call must come through
the tool, not from a session's shell (which Claude Code starts with ``CLAUDECODE`` set), and from a
session that worked only in m2b's folder for sweeps (``is_sweep_session``), so a session that sets
the mark in its own shell gains nothing.
"""

from __future__ import annotations

import contextlib
import dataclasses
import datetime
import json
import os
import re
import shutil
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path

from m2b import claude_code, launcher, session_places
from m2b.curate.model import FENCE_ENVIRONMENT, run_supervised
from m2b.paths import MachinePaths
from m2b.radar.sources import Source

SWEEP_RUN_VARIABLE = "M2B_RADAR_SWEEP_RUN"
SWEEP_PROMPT = "/m2b:radar sweep"
SWEEP_FOLDER = "radar-sweep"
BUILT_IN_TOOLS = ("Skill", "Bash", "Read", "Glob", "Grep", "ToolSearch")
RADAR_TOOL = "mcp__m2b__radar"
# The skill and the commands the sweep runs, nothing more: the sweep adds through the tool alone.
SWEEP_RULES = (
    "Skill(m2b:radar)",
    "Bash(m2b radar sweep)",
    "Bash(m2b radar checked *)",
    "Bash(m2b radar held *)",
    "Bash(m2b radar)",
    RADAR_TOOL,
    "Read",
    "Glob",
    "Grep",
)
# One run, until the driver's settings: a day of a mailbox and a chat took 65 s, 16 turns and
# 0.98 USD at the API price with Sonnet when measured on 2026-12-07.
MODEL = "sonnet"
MAX_TURNS = 120
MAX_BUDGET_USD = 3.0
TIMEOUT_SECONDS = 15 * 60
UNPROVEN = "the run did not say which tools it had, so its fence is unproven"
# How long a failed run's transcript stays for a look at what went wrong.
KEEP_FAILED_DAYS = 7


def sweep_folder(machine: MachinePaths) -> Path:
    """The folder every sweep run works in, m2b's own, under its state."""
    return machine.state_dir / SWEEP_FOLDER


def transcripts_folder(machine: MachinePaths, environ: Mapping[str, str]) -> Path:
    """Where Claude Code keeps the transcripts of the runs: its folder for the folder for sweeps, named
    after the path as it resolves (a run's working folder is that one) with every character but a
    letter or digit made a hyphen."""
    key = re.sub(r"[^A-Za-z0-9]", "-", os.path.realpath(sweep_folder(machine)))
    return claude_code.transcripts_folder(environ) / key


def remove_transcript(machine: MachinePaths, environ: Mapping[str, str], session: str) -> None:
    """Removes a run's transcript and the folder beside it that holds its long tool results."""
    if not session_places.is_session_id(session):
        return
    folder = transcripts_folder(machine, environ)
    # A file that cannot be removed now is old in seven days, and the next start removes it then.
    with contextlib.suppress(OSError):
        (folder / f"{session}.jsonl").unlink(missing_ok=True)
    shutil.rmtree(folder / session, ignore_errors=True)


def remove_old_transcripts(machine: MachinePaths, environ: Mapping[str, str], now: datetime.datetime) -> None:
    """Removes the transcripts of runs, and their folders, last written more than ``KEEP_FAILED_DAYS``
    before ``now``; nothing else in Claude Code's folder for the folder for sweeps."""
    folder = transcripts_folder(machine, environ)
    cutoff = (now - datetime.timedelta(days=KEEP_FAILED_DAYS)).timestamp()
    try:
        entries = list(folder.iterdir())
    except OSError:
        return
    for entry in entries:
        session = entry.name[: -len(".jsonl")] if entry.name.endswith(".jsonl") else entry.name
        if not session_places.is_session_id(session) or entry.is_symlink():
            continue
        try:
            if entry.stat().st_mtime >= cutoff:
                continue
        except OSError:
            continue
        if entry.is_dir():
            shutil.rmtree(entry, ignore_errors=True)
        else:
            with contextlib.suppress(OSError):
                entry.unlink(missing_ok=True)


def sweep_command(
    executable: str,
    plugin_dir: Path,
    sources: Sequence[Source],
    model: str,
    max_turns: int,
    max_budget_usd: float | None,
) -> list[str]:
    command = [executable, "-p", SWEEP_PROMPT, "--setting-sources", "project", "--model", model]
    command += ["--max-turns", str(max_turns)]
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


@dataclass(frozen=True)
class SweepRun:
    """How one run ended: ``error`` is None where it finished well; the denied calls either way."""

    error: str | None
    seconds: float
    turns: int | None
    cost_usd: float | None
    denials: tuple[str, ...]
    # The run's session, from the line that starts it: its transcript has this name.
    session: str | None = None


class _BeyondTheFenceError(Exception):
    """Claude Code started the run with more than its fence lets it have."""


def plugin_root() -> Path:
    """The core plugin a run loads with ``--plugin-dir``: the one this code belongs to."""
    return launcher.PLUGIN_ROOT


def run_sweep(
    command: Sequence[str],
    machine: MachinePaths,
    environ: Mapping[str, str],
    timeout: float = TIMEOUT_SECONDS,
    pass_fds: Sequence[int] = (),
) -> SweepRun:
    """Runs one sweep from m2b's folder for sweeps and reads how it ended. Before the model answers,
    Claude Code names the session's tools and permission mode; a run with a built-in tool beyond the
    six, or in another mode than ``dontAsk``, is stopped there. A ``ModelUnreachableError`` where
    the program cannot be started."""
    folder = sweep_folder(machine)
    folder.mkdir(parents=True, exist_ok=True)
    result: dict[str, object] | None = None
    said_its_tools = False
    session: str | None = None

    def read(raw: bytes) -> None:
        nonlocal result, said_its_tools, session
        message = _message(raw)
        if message.get("type") == "system" and message.get("subtype") == "init":
            named = message.get("session_id")
            session = named if isinstance(named, str) and session_places.is_session_id(named) else None
            beyond = _beyond_the_fence(message)
            if beyond:
                raise _BeyondTheFenceError(beyond)
            said_its_tools = True
        elif message.get("type") == "result":
            result = message

    try:
        # ``pass_fds`` hands the chain's lock to the run, so a killed driver leaves the sweep locked
        # until the run is gone, as a curation run does.
        end = run_supervised(command, folder, sweep_environment(environ), timeout, pass_fds=pass_fds, on_line=read)
    except _BeyondTheFenceError as error:
        return SweepRun(str(error), 0.0, None, None, (), session)
    if end.timed_out:
        return SweepRun(f"the run timed out after {timeout / 60:.0f} minutes", end.seconds, None, None, (), session)
    if result is None:
        return SweepRun(f"the run ended without a result: {end.failure()}", end.seconds, None, None, (), session)
    turns = result.get("num_turns")
    cost = result.get("total_cost_usd")
    finished = SweepRun(
        None,
        end.seconds,
        turns if isinstance(turns, int) else None,
        float(cost) if isinstance(cost, (int, float)) else None,
        _denials(result),
        session,
    )
    subtype = result.get("subtype")
    if subtype == "error_max_turns":
        return _failed(finished, f"the run stopped at its turn limit ({MAX_TURNS})")
    if subtype == "error_max_budget_usd":
        return _failed(finished, f"the run stopped at its budget ({MAX_BUDGET_USD:g} USD)")
    if result.get("is_error") or subtype != "success":
        said = " ".join(str(result.get("result") or "").split())[:200]
        return _failed(finished, f"the run failed ({subtype}){': ' + said if said else ''}")
    if not said_its_tools:
        return _failed(finished, UNPROVEN)
    return finished


def _failed(run: SweepRun, error: str) -> SweepRun:
    return dataclasses.replace(run, error=error)


def _beyond_the_fence(start: Mapping[str, object]) -> str | None:
    tools = start.get("tools")
    if not isinstance(tools, list):
        return "the run named no tools, so its fence is unproven; stopped"
    built_in = sorted(str(tool) for tool in tools if not str(tool).startswith("mcp__"))
    beyond = [tool for tool in built_in if tool not in BUILT_IN_TOOLS]
    if beyond:
        return f"the run started with {', '.join(beyond)} beyond the six tools of a sweep; stopped"
    mode = start.get("permissionMode")
    if mode != "dontAsk":
        return f"the run started in permission mode {mode!r}, not dontAsk; stopped"
    return None


def _message(raw: bytes) -> dict[str, object]:
    try:
        message = json.loads(raw.decode("utf-8", errors="replace"))
    except ValueError:
        return {}
    return message if isinstance(message, dict) else {}


def _denials(result: Mapping[str, object]) -> tuple[str, ...]:
    raw = result.get("permission_denials")
    entries = raw if isinstance(raw, list) else []
    return tuple(str(entry.get("tool_name") or "a tool") for entry in entries if isinstance(entry, dict))
