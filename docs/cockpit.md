# The Cockpit

The Cockpit is the tab `Cockpit` in the m2b pane and the session you manage your day from. The tab
shows the day (events, tasks due, follow-ups due), how far each source of your [radar](radar.md) was
read, what waits for your yes, and the radar's three lists. From any session, one press or
`/cockpit` takes you to the Claude Code session in your Cockpit folder, where you plan and ask.

```text
m2b pane, tab Cockpit
  Your Cockpit
    [ go ] to the session in ~/Cockpit
  Today
    09:00-10:00  Planning with Acme
    due today    Send the offer
  Sources
    Mail: read until 2026-03-14 17:00
    [ sweep ]
  You promised
    Dana: Send the offer
```

<sub>Invented lines on a demo machine; [the band](band.md#what-you-promised-what-waits-on-you) shows
each part in full.</sub>

## Setting it up

1. Turn on what fills the radar: `on` in the tab (sessions add what you promise), `set up sources`
   (a session writes `radar/sources.md` with you) and `daily` (a sweep reads your sources once a day).
   The part `How the radar fills` at the top of the tab names each step as set or with its press.
2. Name your Cockpit folder, the folder you manage your day from, in a terminal of your own:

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
- **In the Cockpit folder itself** the pane that opens by itself opens on the tab `Cockpit`.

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
