# Cost and privacy

What a curation run and a sweep of your radar cost, which steps call a model, and what each of them
hands it.
[What runs on your machine](../README.md#what-runs-on-your-machine) is the overview of what m2b
starts and when; [SECURITY.md](../SECURITY.md) says what a hostile note can do and how a model
step is fenced.

## What a run costs

A curation run uses your Claude Code login, with Haiku by default. Measured on
2026-11-08 with Claude Code 2.1.319: a run over five captures took 48 seconds and 31 turns,
read about 365,000 input tokens (338,000 of them from Claude Code's prompt cache) and wrote 8,000;
Claude Code put it at US$0.013 at API prices. A run with nothing to read (an empty inbox, nothing
expiring, no memory link to repair, and while your sessions are read no prompt and no change to your
lessons or the files every session loads) uses no model. A run that starts after your answers to
proposals ([When it runs](curation.md#when-it-runs)) is a whole run with every step: it files a
capture for each proposal you kept and, where your sessions are read, reads what you typed since
the last reading; `curation.run_after_answers` set to `false` keeps it from starting. m2b does
not record what a run used:
`curation.max_turns` and `curation.max_budget_usd` cap a model step, and `curation.paused` stops
the runs that start by themselves ([Configuration](configuration.md)).

## Which steps call a model, and what reaches it

**The model.** A curation run calls a model, and only for a step with something to read:
ingest for new captures, refresh for a fact past its day, lint for a broken link in memory with
exactly one candidate, the reading of your sessions once in a run while it is on and you typed
something since the last reading, the check of your lessons against the files every session loads
while the reading is on and those lessons or files changed since the last check, and the worklog's verdict once a day while that add-on is on,
unless the day had no sessions. Each step runs with `curation.model` (`haiku` by default; setup offers `sonnet`
for more careful filing at a higher cost) and stops after `curation.max_turns` turns;
`curation.max_budget_usd`, unset by default, caps its spending. It runs on your Claude Code login
and is billed like your sessions.

A sweep of your radar calls a model too, where you start one or set `radar.sweep` to `daily`
([the radar](radar.md#sources)). In a session it is that session's model. A sweep on its own is
Claude Code sessions of its own with `sonnet`, each at most 120 turns and US$3 by Claude Code's
estimate, at most 6 runs or 15 minutes a sweep. Measured on 2026-12-07: a day of one mailbox and one
chat took 65 seconds, 16 turns and US$0.98 at API prices. The pull requests in the radar cost no
model: code reads them.

**What reaches the model.** In a curation step: what the step's rules allow, nothing else. Ingest
and lint read the captures and memory files, ingest also a picture or a document in the inbox, a
PDF up to its 60th page; refresh reads the distillate, the fact files that are
due and any archive file; sorting reads memory. Ingest, lint, `--refresh-all` and the worklog step
also get `m2b search` results over inbox, archive and memory. The reading of your sessions sends
the distillate, up to 30 proposals you kept and 30 you dropped lately and 30 that wait, each with
the words it stood on, the lessons you kept, and, per session, its folder, its day and the prompts you typed, with what
you pasted into them, beside each the last 500 characters of Claude's answer before it and the
shell commands of that turn, and in a project's repository the paths of the files the session wrote
there, redacted, to a model that can call nothing. Where it found a lesson, a second call that can
call nothing gets the lesson and the lines of the files a session in its folder starts with (your
`CLAUDE.md` and `CLAUDE.local.md` files and the rules under `.claude/rules/`, in `~/.claude/` and in
the folders up to your home folder, Claude Code's memory, the output style), redacted the same way.
At every reading, when the lessons every session starts with or the files every session loads
changed since the last check, a third call that can call nothing gets those lessons with
`~/.claude/CLAUDE.md`, its rules without `paths` and the output style chosen there; it may start in
a run in which you typed nothing. With the worklog add-on, its step sees the period's prompts and last
answers, commits and session folders, the inbox and memory (below). In a sweep of your radar: what
is new in the sources `radar/sources.md` lists, your mail and chat among it, at most 30 items a
source in a run, read by Claude Code from files or with the connectors of your claude.ai account. In
every session:
the distillate, the lessons you kept, the routing rule and the notices at session start; in your
Cockpit folder also your radar's open entries with who and what, how far each source was read, and
before each prompt what changed on it and the day; before a
prompt that names a topic, that topic's facts; before a Bash call whose command holds a lesson's
words, that lesson; and what you ask it to look up, search hits or a fact's file or a note
read whole. Of a document in the archive, m2b's search tool and skill hand a session the note and
the outline in it, never the document.

**What a session writes into the store when it hands in.** Off until you turn `sessions.propose`
on. Then the agent of a session can hand in a proposal with words from what it read for you: a
quote of up to 500 characters from a mail, a document, a page or a command's output lies in the
store's state and syncs with it, with the session's id, the tool's name and the time, until you
answer the proposal and for 90 days after. No model is called for it: the check at the call and
the run that takes the proposal in are code. The tool's description, about 3,200 characters, is
part of every session that has the tool. A session in a folder or repository you leave out hands
nothing in; what a session read through a connector or the web is not covered by that rule
([Security](../SECURITY.md#what-a-session-hands-in)).

**What the worklog reads** (only while on, only on the curating machine): the herdr events its
recorder writes to `~/.local/state/m2b/worklog/`, the prompts and the end of each session's last
answer from your Claude Code transcripts for the period (with credentials and long tokens
redacted, and without a prompt a plugin, a finished task or another session sent), your own git commits (their subjects redacted the same way), and the inbox. Of the
work you tell it to leave out, by folder or by git remote, it keeps nothing; its model step may also search the archive. Its
ledger with time spans and booking proposals lands in the store under `state/addons/worklog/`.
A time span is when a workspace was in use: an agent at work (up to 30 minutes past its last sign
of life, so a machine asleep does not count), the workspace in focus (up to 10 minutes after each of
its own events, because herdr cannot tell typing from looking), or messages in its transcript at most
15 minutes apart, merged across gaps of up to 15 minutes; waiting for an approval does not count.
The same minutes count once, also when a workspace is closed and opened again. An agent left working
on its own, a loop through the night for one, counts as well, so check a booking proposal before you
enter it. A stretch the recorder did not record, because herdr was not running or the machine slept,
is named in the note as not recorded, never read as a time without work. The
[worklog page](addons/worklog.md#time-spans) has the rules.
