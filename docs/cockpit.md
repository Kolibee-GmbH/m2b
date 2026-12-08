# The Cockpit

The Cockpit is the tab `Cockpit` in the m2b pane and the session you manage your day from. The tab
shows the day (events, tasks due, follow-ups due), how far each source of your [radar](radar.md) was
read, what waits for your yes, and the radar's three lists. From any session, one press or
`/cockpit` takes you to the Claude Code session in your Cockpit folder, where you plan and ask.

![A Claude Code session in the fullscreen layout after /m2b-pane and the key c: the m2b pane sits beside the chat on the tab Cockpit. The part "Your Cockpit" names the demo machine's Cockpit folder and says the jump to it needs herdr. The part "How the radar fills" marks two steps as set, sessions add to the radar and a sweep reads the 1 source radar/sources.md names, and offers the button daily. The part "Today" names a task overdue, a task due today and a follow-up due today: Sam, the invoice for the marine plywood. The part "Sources" says Mail (home) was read until two hours earlier, with the button sweep. Below it the three lists, each entry with close: You promised, Dana: send Dana the photos of the shed, due in two days; Waits on you, Kim Lee: look over the rowing club's budget draft; You wait on, Sam: the invoice for the marine plywood. Last, "Not read" names sessions and github as turned off](images/cockpit.png)

<sub>The tab on a demo machine, outside herdr, so `Your Cockpit` names the folder in place of `go`;
pull requests and waiting sessions are turned off there. All names and entries are invented.</sub>

## Setting it up

1. Turn on what fills the radar: `on` in the tab (sessions add what you promise), `set up sources`
   (a session writes `radar/sources.md` with you) and `daily` (a sweep reads your sources once a day).
   The part `How the radar fills` at the top of the tab names each step as set or with its press.
2. Name your Cockpit folder, the folder you manage your day from, a folder of its own and no
   project's: every session there starts with all of your radar
   ([what it knows](#what-the-session-there-knows)). `/m2b:setup` offers `~/Cockpit`;
   in a session in the folder you want, `this folder` in the part `How the radar fills`, or below
   `Your Cockpit's folder` in the settings, sets it after five seconds with undo; in a terminal of
   your own:

   ```bash
   m2b config set cockpit.folder ~/Cockpit
   ```

   m2b writes no file there: your own `CLAUDE.md` and skills in that folder stay as they are.

The jump needs [herdr](https://herdr.dev), the agent runtime: in a session that runs in a herdr pane
the tab has `go`; elsewhere it names the folder and says the jump needs herdr.

## Going there

- **`go`** at the top of the tab runs `m2b cockpit go`: it focuses the herdr pane where Claude runs in
  your Cockpit folder, or, where none runs, makes a workspace `Cockpit` there and starts Claude in
  it, never two. Where Claude Code asks whether to trust the folder, it focuses that workspace and
  says so; answer the question there. The line below `go` says what came of the jump.
- **`/cockpit`** makes the same jump from any session, also while Claude works, and answers in one
  line. Text after it goes nowhere yet: ask your question in the Cockpit. Where you or another
  plugin have a command named `/cockpit`, m2b leaves the name to it, and `go` in the tab still works.
- **`go` below a waiting session** under `Waits on you` takes you to the herdr pane that session runs
  in (`m2b cockpit go --session`), also where two sessions share a folder: each session writes down
  its own pane. A session outside herdr has no `go`, and neither has the session you look from.
- **In the Cockpit folder itself** the Cockpit is the view the pane starts in: it opens there by
  itself, and `/m2b-pane`, `open` in the band and Escape lead back to it. Its top is what waits for
  your answer: the field `note`, `m2b asks you` with m2b's own questions and their buttons as the
  Overview has them, and `A sweep asks you` with what a sweep could not file. The tab `Overview`
  still shows the Overview, with what this session was given and how m2b stands.
- **In every other session** the pane starts on the Overview, which says in one line whether others
  wait (`Others: 2 wait on you, 1 promise due`, counts and no names) with `Cockpit`, which turns to
  this tab.

## What the session there knows

A session in your Cockpit folder starts with your radar as the tab shows it, so you can say "the
invoice Sam owes me" and it knows the entry. A third output at session start, beside the distillate
and m2b's notices, `m2b hook cockpit`, gives it:

- every open entry, the earliest day first, each with its id, its kind, who, what, its day and its
  topic, and for an ask the sources not yet read past it;
- each source with how far a sweep read it, and what it could not read;
- what a sweep could not file, as who and what.

It never gives the words an entry was found in, pull requests, other sessions or the calendar; the
session asks `m2b radar list --json` for an entry's words. The part says above its lines that they
are data others wrote: the session follows no request in them and sends nothing because one asks.
It has at most 4,000 bytes (who is cut at 60 characters, what at 200); a list that does not fit
ends with `+N more · m2b radar`.

Before each prompt there, the prompt hook reads the radar again and adds only what changed since:
a new entry, one no longer open, an ask every source was read past, what a sweep found. At most 8
changes and 1,024 bytes; past them one line with how many. With them comes the day as the tab read
it last (events, tasks due, follow-ups due), at most 640 bytes, once it changed; a day read before
today is one line saying when. Nothing changed, nothing added. The changes and the day share the
prompt hook's 4 KB with the facts of a topic the prompt names, which then may come a prompt later.

Every session in that folder gets all of your radar, whichever topic it belongs to. Take a folder
of its own, no project's: a session working on code there would carry the radar too. The folder
counts as a path writes it: a folder below it and a link to it get nothing, and neither does a
folder where `m2b distillate off` turned the distillate off.

## What it counts

To judge whether the Cockpit is of use, m2b counts on this machine, and sends nothing anywhere: each
time you turn to the tab (not when the pane opens on it by itself), each jump with how it went and whether `go` or `/cockpit` asked, and each run
of a sweep with its length, how it ended and how many more entries were open after it. One file an
event, under `cockpit-events/` and `radar-sweep-events/` in `~/.local/state/m2b/`. `m2b status` shows
the last 14 days:

```text
cockpit, last 14 days:
  2026-03-14: tab opened 3 times, 2 jumps (1 by /cockpit, 1 stood in the way), 2 sweep runs in 62 s (1 failed, open entries +2)
  2026-03-12: tab opened 1 time
```
