# Architecture

m2b is one Claude Code plugin, `plugins/m2b`. Everything the core does goes through one command,
`m2b`, which skills, hooks, the curation run and outside callers all use; the add-ons have
their own commands beside it (the worklog's `m2b-worklog`) and reach the core only
through `m2b`; of the core's code the worklog imports seven modules that import nothing of the
core but one another: `redaction` and `claude_code`, so that the patterns that find credentials and the list of what
Claude Code writes into a prompt exist once, and `atomic_file` and `store.guard`, so that how a file
is written whole into a synced folder and how an evicted file is told exist once as well, `store.symlinks`, so that how a symlink in the store is told and a file read past none does too, and `session_remotes` and `git_program`, so that which remotes a folder's repository has and which git starts without asking the person anything, and under which settings every git is started, do too. The other exception is the prompt hook, which runs before every prompt and therefore reads the distillate through its own slim
command instead of loading every command; it never writes to the store. The tool hook runs before every Bash call through a slim command of its own as well and reads machine state only, never the store. The model never touches the store except
through a fenced run that may call only the commands its step lists.

The core needs no add-on. Every `scripts/check` proves it: the core's unit tests, and the end-to-end
scenarios that turn no add-on on, run against a copy of the plugin without the add-on's parts.

```mermaid
flowchart LR
  skills[Skills: capture, search, todos, rediscover, setup] --> cli[m2b command]
  hooks[Session-start hooks] --> cli
  prompt[Prompt hook] --> store
  tool[Tool hook] --> state[(Machine state)]
  band[Band mod] --> cli
  outside[Shortcuts, integrations] --> launcher["~/.local/bin/m2b"] --> cli
  cli --> store[(Store folder)]
  cli --> tasks[(Task backend)]
  cli --> runner[Curation run]
  runner --> fenced[Fenced claude -p] --> cli
```

## Where things are

| Folder | What it holds |
|---|---|
| `plugins/m2b/src/m2b/` | the core: `cli.py` (every command), `store/`, `tasks/`, `calendar/` (backends behind one interface each), `radar/` with `commands/radar.py` (the radar's entries in `radar/` of the store: what the owner promised, what waits on him, what he waits on; `sources.py` the owner's list of sources with each source's cursor, gaps and switch, `sweep_run.py` the fenced sweep run, `sweep_chain.py` its runs one after another and the daily start, `pending.py` what a run could not file, `cockpit.py` the last answer of the tab's read, kept in the state folder, `cockpit_start.py` the radar a session in `cockpit.folder` starts with, `cockpit_session.py` what that session was given, noted by ids in the state folder, and what changed since, which the prompt hook adds), `config/` (`config.json`, `store.json`, `profile.json`, and in `catalog.py` every setting of the three once, which `m2b settings` lists), `curate/` (the run, the fenced model step in its two forms, a skill with its rules or a text to read with nothing to call, the run record, the commit of a run in a store that is a git repository), `sessions.py` (what the person typed and pasted, from Claude Code's transcripts), `session_places.py` (every text of one session a quote can stand in, and where the session worked), `folders_left_out.py` (which work m2b never reads, one rule for the reading of a period and for a session that hands in), `handed_in.py` (a proposal a session hands in, checked against its transcript), `redaction.py` (credentials out of such text), `glean.py` with `glean_instruction.md` (what a model is asked to propose for the memory from typed prompts, the form of its answer, and the checks code runs on it), `curate/glean_step.py` (the run's step that reads a period's sessions and asks, only while `curation.read_sessions` is on), `proposals.py` (what was proposed, in `state/core/proposals.json`), `proposal_answers.py` (keep and drop, one added file each) with `commands/proposals.py` (`m2b proposals`), `proposals_task.py` (the one task in the task list while proposals wait), `harvest.py` (the run's first step, which settles candidates and answered proposals into captures, writes the lessons kept into `memory/lessons/`, keeps the fixes and removes a lesson a kept one replaces), `kept_edits.py` (in the same step, before ingest's snapshot of `memory/`: a kept edit becomes its fact file where the file still has the hash the copy was made from and the text has a fact file's form), `current_topics.py` (a current item above the topics that names one topic, moved under it by lint in code), `capture_file.py` (a file a session names, copied into the inbox with a note beside it), `source.py` (one fact file or one note of the archive, read whole by its name), `corrections.py` (the corrections and kept edits in the inbox that name a fact file, which the pane's view of that file shows), `fact_edit.py` (`m2b store edit`: the editing copy of a fact file in the machine's state folder, opened in the system's text editor, and its `--keep` and `--discard`), `viewer.py` (a PDF or a picture of the archive, opened in the system's viewer), `hooks.py` (session start: the distillate, m2b's notices, the routing rule and the lessons in a second output, and in `cockpit.folder` the radar in a third), `prompt_hook.py` (before every prompt, with its own command `bin/m2b-prompt-hook` so it does not load every command), `repository_places.py` (where the repository a project topic names lies on this machine, from the session-start notes of `session_remotes.py`), `project_capture.py` (a project the owner makes known, a capture of a fixed form) with `project_proposals.py` (a repository worked in on two days, proposed as a project by the reading), `project_files.py` (the files a session wrote in a project's repository, which the reading shows and a pointer names), `lessons.py` (the lessons kept under `memory/lessons/` and the block every session starts with), `kept_lessons.py` (a lesson kept in a session, waiting for the next run), `lesson_sources.py` with `lesson_sources_instruction.md` (a second model step without tools that reads what the files a session loads say of a proposed lesson: a fix, a pointer or a lesson), `lesson_recheck.py` with `lesson_recheck_instruction.md` (whether a file every session loads now states a lesson of the block, asked again at each reading when the lessons or those files changed), `lesson_counts.py` (how often the owner corrected Claude again on a kept lesson), `lesson_check.py` ("Still needed?" for an action lesson that did not fire for 30 days and a lesson of the block not corrected again for 60), `question_ledger.py` (how such a question and "Still current?" of `current_check.py` are asked, remembered and settled in the task list), `action_lessons.py` with `tool_hook.py` (the action lessons in machine state and the hook before each Bash call, with its own command `bin/m2b-tool-hook`), `fixes.py` (a fix kept for a file Claude reads, which a session applies in its place), `start_size.py` (how large everything a session in a folder starts with is, for `m2b status`), `cockpit_go.py` (`m2b cockpit go`, the jump to the session in `cockpit.folder` through herdr, under a lock, and with `--session` to the herdr pane a waiting session's file in `radar/sessions.py` names), `cockpit_counts.py` (the Cockpit's use, one event file each in the state folder, and the last 14 days of it for `m2b status`), `addons.py` (the add-ons and their steps) |
| `plugins/m2b/src/m2b_worklog/` | the worklog add-on; it calls the core only through the `m2b` command, as an integration would, and imports its `redaction`, `claude_code`, `atomic_file`, `store.guard`, `session_remotes` and `git_program` |
| `plugins/m2b/skills/` | one folder per skill; the ones a curation run starts (`ingest`, `refresh`, `sort-facts`, `lint`, `worklog-verdict`) say so in their description |
| `plugins/m2b/hooks/` | `hooks.json` (session-start commands, the prompt hook, the tool hook before each Bash call and the band mod), `register.tsx` and its helpers (the band; `radar-tab.tsx` and `cockpit.ts` the tab `Cockpit`, its jump and `/cockpit`) |
| `plugins/m2b/recorder/` | the worklog's herdr recorder, copied out of the plugin when set up |
| `plugins/m2b/tests/band/` | the band's tests, which Claude Code's test kit looks for in the plugin's folder |
| `tests/unit/` | the core's unit tests, outside the plugin's folder so that an install does not copy them; `addons/<add-on>/` the add-ons', which also hold what an add-on has to keep of the core's rules, so that the core's tests read no file of an add-on; `fakes/` the scripted stand-ins for `claude`, `reminders` and `osascript` |
| `tests/e2e/` | end-to-end scenarios against a temporary store |
| `tests/glean/` | an invented day of prompts, typed and pasted, which `scripts/glean-eval` asks a model about |
| `tests/ingest/` | an invented store and inbox, which `scripts/ingest-eval` has a model file in a real curation run |
| `tests/fence/` | the skill `scripts/fence-probe` starts as a curation step: the calls a step must not be able to make |
| `scripts/` | `check` (the whole proof), `e2e`, `promises`, `trigger-check`, `glean-eval`, `ingest-eval`, `fence-probe`, `no-model`, `readme-images`, `readme-demo`, `evals-page`; `repo_tools/core_alone.py` lists what in the plugin's folder belongs to each add-on and runs the core without it |

## Three rules the code keeps

1. **Clients only add.** Skills, a Shortcut you write and integrations write new files into `inbox/`
   and new tasks; the todos skill ticks a task you say is done, and the band's pane ticks or drops
   a task on your press: one of yours with its mark in the tab `Tasks`, a curator task with keep,
   drop or `ok`. A correction of a fact (`m2b capture --about`) and a kept edit of a fact file
   (`m2b store edit --keep`) are new captures too, which name the fact file they are about; the
   edit itself is made on a copy in the machine's state folder, outside the store. Only the
   curation run moves, renames or edits, and only on the machine `store.json` names: its harvest
   step puts a kept edit in place, and ingest applies a correction. The radar's entries in
   `radar/` are the owner's own list, as the markdown tasks are: `m2b radar` adds, closes, reopens
   and edits them in place, outside a curation run; a close and an entry on the owner's yes are
   refused inside Claude Code.
2. **"Could not look" is never "nothing there".** Every answer that depends on a backend says
   when it could not reach it; an evicted iCloud file is named, never read, never counted as
   missing.
3. **The model is fenced.** A model step runs `claude -p` from an empty folder with
   `--setting-sources project`, this plugin alone, `--permission-mode dontAsk`, the step's rules,
   only the tools those rules name, no MCP server, no `CLAUDE.md`, no transcript, Claude Code's
   own folder denied,
   `curation.model` and `curation.max_turns`. A denied call fails the step and reaches the review,
   and a session that Claude Code starts with more tools than the step's is stopped at once.
   A step that only reads a text and answers gets no plugin and no tool at all, and one turn.
   What a step did to `memory/` is compared in code with a snapshot from just before it
   (`curate/memory_guard.py`): no step may change a file under `memory/lessons/`, refresh is held to
   its due facts, ingest and lint have the facts lines they removed or rewrote listed in the review.
   The radar's sweep run is fenced otherwise, as it has to read the owner's mail and chat: from
   m2b's folder for sweeps, with the connectors of the account, six built-in tools and an allow
   list of the sweep's own and of the read tools each source names, every tool that writes refused
   by its name; it adds only through the radar tool, which checks the words it stands on
   (`radar/sweep_run.py`).

## What it relies on in Claude Code

Documented features: plugins, skills, command hooks, `CLAUDE_PLUGIN_ROOT`, `bin/` on the Bash
`PATH`, headless `claude -p`. Beyond them, `plugins/m2b/src/m2b/claude_code.py` lists the internals
(`installed_plugins.json`, `enabledPlugins`, transcript files, the mod API) and what breaks when
each changes; `m2b doctor` checks the one the launcher needs.

## Where the reasons are

[Behavior](behavior.md) lists what m2b promises (B IDs) and the defects it must not have (X IDs);
the tests name the IDs they pin. Why a module works the way it does stands in its docstring, next
to the code it explains.
