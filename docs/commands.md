# Commands

Everything you can say, type after a slash, or run as `m2b` in a terminal, in one place. Most days
need none of it: you say what you want kept or want to know, and the session does the rest.

- [What you say in a session](#what-you-say-in-a-session)
- [Slash commands](#slash-commands): `/m2b:...` for skills, `/m2b-...` for the band
- [The `m2b` command](#the-m2b-command), for a terminal, a script or a schedule
- [Exit codes](#exit-codes)

## What you say in a session

| You say | What answers | What happens |
|---|---|---|
| "remember that the spare key is under the blue pot", "note this" | the note tool, or the `capture` skill where the band does not run | one file in `inbox/` with your words; the next curation run files it |
| "remind me to call the plumber on Friday" | the same | the note, and a task due that day in your task list |
| "keep this contract, ~/Documents/lease.pdf" | the `capture` skill, and Claude Code asks you before the copy | a copy of the file in `inbox/` with a note beside it that holds your words; the next curation run reads it |
| "put it in my calendar: dentist, Tuesday at 10" | the `capture` skill | an event in the calendar you name (macOS, with a calendar set up) |
| "remember this project", "merk dir dieses Projekt" | the `capture` skill | `m2b capture --project` keeps the project with the address of the folder's git remote; the next curation run makes it a topic, which then comes into a session that names it, with the folder it lies in on that machine. Without a remote nothing is kept |
| "keep this as a lesson: run the whole proof only with a reason, when you start scripts/check" | the `capture` skill | `m2b lesson add` keeps it, after Claude Code asks you; the next curation run files it under `memory/lessons/`. A lesson about a command then stops the first Bash call of a session whose command holds its words, with the lesson as the reason, and comes beside the next; any other lesson comes into every session's start |
| "keep this as a fix: CLAUDE.md, the line about the whole proof is out of date, it should say ..." | the `capture` skill | `m2b fix add` keeps the fix in the store; the next session in a clone of that repository, or on this machine for a file under `~/.claude/`, names it, applies it with you and marks it done on your word |
| "what did I note about the shed?" | the search tool, or the `search` skill | the lines that match, each with its file |
| "what exactly does the rowing club's handbook say about lockers?" | the same, called with the fact file's name | the whole fact file, then the note of the document behind it with its outline |
| "what's open?", "what's on today?" | the `todos` skill | open tasks by due date, and today's events where a calendar is set up |
| "I returned Sam's ladder, tick it off", "the paint task is done" | the `todos` skill | ticks that task in your list; asks when more than one fits |
| "show me something old", "what did I note last spring?" | the `rediscover` skill | one or a few old notes, each with the reason it was picked |
| "is my second brain working?" | the `m2b` skill | what m2b is and what to type; `/m2b:m2b status` and `/m2b:m2b doctor` then show the state and check the machine |

A sentence on its own, such as "Dana's birthday is on 3 March", stays part of the conversation.
Say that you want it kept.

## Slash commands

There are two spellings, and they are two different things:

- **A name with a colon, `/m2b:search`, is a skill.** Claude reads the skill and acts on it, so it
  takes a model turn. Skills work in every session where the plugin is on.
- **A name with a dash, `/m2b-search`, is a command of the band.** It runs at once, without the
  model, also while a turn is working. It needs the band, so mods on in Claude Code
  ([The band](band.md#what-it-needs)).

### Skills

| Skill | What it does |
|---|---|
| `/m2b:m2b` | says what m2b is and what to type; `/m2b:m2b setup` guides through setup, `/m2b:m2b status` shows the inbox, the last curation run and the backends, `/m2b:m2b doctor` checks the machine, `/m2b:m2b addons` shows the add-ons. Claude Code also runs it for `/m2b` alone; the pane is `/m2b-pane` |
| `/m2b:setup` | sets this machine up, for a new store or one another machine already uses; `/m2b:m2b setup` starts it |
| `/m2b:capture` | captures a note, a task, a file you name with its path or a calendar entry; saying "remember ..." does the same |
| `/m2b:search` | searches archive, memory and inbox in full text |
| `/m2b:todos` | open tasks by due date, and today's events; ticks a task you say is done |
| `/m2b:radar` | sweeps the radar: reads the sources `radar/sources.md` lists from where the last sweep stopped, adds what you promised, what waits on you and what you wait on, closes the waits that came, and shows the radar; reads only, never sends or moves anything in a source |
| `/m2b:rediscover` | brings one or a few old notes back into view |
| `/m2b:worklog-setup` | sets up the worklog add-on on the curating machine; `/m2b:worklog-setup remove` turns it off and takes its parts out again ([Worklog](addons/worklog.md)) |

Five more skills belong to the curation run, which starts each of them fenced: `/m2b:ingest`,
`/m2b:lint`, `/m2b:refresh`, `/m2b:sort-facts` and `/m2b:worklog-verdict`. Typed in a session they
do not do their work there. The first three start a curation run in the background, as
`m2b curate --force --detach` does; `/m2b:sort-facts` starts `m2b curate --sort-facts --detach`;
`/m2b:worklog-verdict` says that the worklog is written once a day by the curation run.

### Commands of the band

| Command | What it does |
|---|---|
| `/m2b-pane` | shows in the m2b pane its overview: what waits for you, what is due today, what m2b gave this session and how m2b itself stands; there the field `note` writes a note at once, with the day of its task, a press shows a topic's lines, turns m2b off in the session's folder or, on the machine that curates, starts a curation run (`curate now`), and the tabs above lead to the other views, of which `Tasks` (every open task, with a mark `○` to tick it) and `Facts` (what m2b knows, each fact a row that opens its file, where `correct` and `edit` change it, and a field `search` above) have no command of their own; under the fullscreen layout that pane opens by itself |
| `/m2b-note [--due <day>] <text>` | writes the text into the inbox at once, through `m2b capture`; `--due today`, `tomorrow` or `YYYY-MM-DD` also makes a task due that day |
| `/m2b-search [--word] <text>` | shows the hits of `m2b search` in the m2b pane; `--word` matches whole words only |
| `/m2b-review` | shows the last curation run in the m2b pane: every finding, candidate and question |
| `/m2b-proposals` | shows what your sessions proposed for your memory, each to keep or drop |
| `/cockpit` | goes to the session in your Cockpit folder (`cockpit.folder`) through `m2b cockpit go`, inside herdr, also while Claude works, and answers what came of it; a question typed after it is sent nowhere. Where a command of yours or of another plugin is named `/cockpit`, m2b registers none |
| `/m2b-settings` | shows every setting of m2b in the m2b pane, sorted by what you want from m2b, each with what it does and, for a switch, its values to press; it takes no value and answers none ([The band](band.md#every-setting-in-the-pane)) |

## The `m2b` command

Setup writes `~/.local/bin/m2b`. On macOS that folder is not on the `PATH` by default;
[Getting started](getting-started.md#in-claude-code) has the line to add. `m2b --help` lists the commands, `m2b <command>
--help` the options of one, `m2b --version` prints the version. A command that groups actions,
such as `m2b tasks`, prints its help when named alone. Where a line below has `[--json]`, the
command answers as JSON with it.

### Every day

| Command | What it does |
|---|---|
| `m2b capture [--follow-up <day>] [--quiet] [--project] [--about <fact file>] [--source <name>] [--json] <text>` | writes a new note into the inbox; with `--follow-up YYYY-MM-DD` also a task due that day; `--quiet` keeps the note out of everything proactive; `--project` keeps the project of the working folder, named by its git remote, and says so instead where the project already has a topic or its capture waits, and refuses a folder without a remote with exit 2, and together with `--follow-up` with exit 2; `--about dana.md` names the fact file of `memory/` the text corrects, by its name alone: a path, a lesson, `MEMORY.md`, a note's name, a name without `.md` or an empty name end with exit 2, a name `memory/` does not hold with exit 1, and `--about` with `--project` with exit 2, nothing written; `--source` says who wrote it, `cli` when left out ([Integrations](integrations.md)); without text, or with `-`, it reads standard input |
| `m2b capture-file [--source <name>] <path> [<words>]` | copies a file into the inbox, the original stays where it is: the file under a new name and a note beside it with the words (with `-`, from standard input) and the file's original name, which the next curation run reads. A relative path, a folder, a symbolic link, a text file (capture its words with `m2b capture`) and a file over `capture.file_limit_mb` megabytes are refused in one line with exit 2. No skill may run it without asking |
| `m2b search [--any] [--word] [--json] <terms>` | full text over archive, memory and inbox; the terms are one phrase, with `--any` each term counts on its own |
| `m2b source [--json [--viewer]] <name>` | one fact file or note, read whole by its name: the name a distillate line ends with (`dana.md`), or a note's name from the archive (a document's or picture's name answers its note); a fact file with its lines, last day, earlier values and evidence, a note with its words and what curation added, a document's note with its original name and outline. A path or any other name is refused with exit 2; a file not on this machine is named with the command that fetches it. `--viewer` adds for a note whether `m2b store open` opens its file, why not, and where it lies, and for a fact file the captures in the inbox that correct it (`corrections`, each with its name and first line) and its editing copy and the kept edits that wait (`edit`); the pane passes it, the skill `m2b:search` cannot |
| `m2b todos [--json]` | open tasks by due date, and today's events |
| `m2b rediscover [--count <n>] [--month <YYYY-MM>] [--today <day>] [--json]` | old notes back into view, three without `--count`; `--today YYYY-MM-DD` sets the day that counts as today |
| `m2b status [--json]` | the inbox, the last curation run, whether one is due, the backends, how many proposals sessions handed in wait for the next run, and how large everything is that a session in this folder starts with (the `CLAUDE.md` files and rules, the output style, Claude Code's auto memory, m2b's part), in KB and list points with the sum, the share kept of the lessons answered in the last 30 days, and the lessons: how many every session starts with, which are kept at their source, and each lesson (a fix kept from one too) with how often you corrected Claude on it again and, for a lesson about a command, how often it fired in how many Bash calls, the day of the last run that counted one, `not working` where it was corrected within 14 days of that run or at least twice, what waits for the next run, and the words of each correction counted below it, `corrections not counted` where nothing counts them, `could not look` where the lessons cannot be read; and, for each of the last 14 days something was counted, how often the tab `Cockpit` was opened, the jumps to the Cockpit and the runs of a sweep ([the Cockpit](cockpit.md#what-it-counts)) |
| `m2b doctor [--json]` | checks every backend and the programs m2b starts; the first thing to run when something looks wrong |

### Fixes for the files Claude reads

A fix changes a file Claude Code reads as instructions, a `CLAUDE.md`, a rule, an output style or
Claude Code's memory, where it says something wrongly.
m2b keeps it and never writes that file: a session in its place applies it, where you see and
commit the change ([Using m2b](using.md#fixes-for-the-files-claude-reads)).

| Command | What it does |
|---|---|
| `m2b fix add` | keeps a fix, read as one JSON object from standard input: `file` (its path), `wording` (the new text), `why` (what is wrong, one line) and `line` (the line it replaces), which a fix that only adds leaves out. A file under `~/.claude/` waits for this machine; a file in a repository waits for a clone of it, found by its remote. A file in neither, in a repository without a remote, a file Claude Code does not read as instructions, or one that does not hold the line, is refused with exit 2 |
| `m2b fix list [--json]` | every kept fix and what became of it: waiting, done or dropped |
| `m2b fix show <name>` | one fix, whole: the file, what is wrong, the line it replaces and the new wording; a name that is no fix's ends with exit 2, one nobody kept with exit 1, as for `done` and `drop` |
| `m2b fix done <name>` | marks the fix applied, once you confirmed it |
| `m2b fix drop <name>` | gives the fix up |

### Lessons

| Command | What it does |
|---|---|
| `m2b lesson add` | keeps a lesson, read as one JSON object from standard input: `text`, `kind` (`knowledge` or `action`), `title`, for an action `words`, `unless` and `ask`, `replaces` (the file of a standing lesson it takes the place of, removed when it is filed; only after `m2b lesson rewrite` on it), and `for` (`every project`, or `this project`, the working folder's repository by its remote); the next curation run files it under `memory/lessons/`. A knowledge lesson for one project (keep a fix of its `CLAUDE.md` instead), an action lesson without `words`, a lesson of more than one sentence or 500 characters, more than five `words` or five `unless`, and one for this project in a folder without a remote m2b can read are refused with exit 2 |
| `m2b lesson drop <name>` | drops a lesson that does not work, by its file's name as `m2b status` names it: the next curation run removes it; refused from a session's shell |
| `m2b lesson rewrite <name>` | lets a lesson kept with `replaces` naming this one take its place at the next curation run, for two days: the press on `rewrite` in the pane runs it; refused from a session's shell |

### Tasks and calendar

With Markdown tasks, these are how you look at a task's id and tick it in a terminal; with Apple
Reminders the Reminders app does the same. In a session, saying that a task is done ticks it, and
so does the mark `○` before it in the m2b pane's tab `Tasks`.

| Command | What it does |
|---|---|
| `m2b tasks list [--include-completed] [--marker <kind>] [--json]` | every open task with its id, the tasks m2b itself wrote among them: its review task and the "Remember?" candidates |
| `m2b tasks add [--due <day>] [--notes <text>] [--candidate] [--json] <title>` | adds a task and prints its id; with `--candidate` the title is a fact proposed for your memory, a task "Remember? ..." |
| `m2b tasks complete <id>` | ticks a task |
| `m2b tasks drop <id>` | marks a task dropped and completes it; for a candidate this is the "no" |
| `m2b tasks delete <id>` | deletes a task |
| `m2b tasks notes <id> <notes>` | replaces a task's notes |
| `m2b tasks rename <id> <title>` | gives an open task of yours a new title |
| `m2b tasks due <id> <day>` | gives an open task of yours a new day (`YYYY-MM-DD`, `YYYY-MM-DD HH:MM` or `none`) and prints its id, which with Apple Reminders is a new one |
| `m2b calendar list [--writable] [--json]` | the calendars, or only those an event can be added to |
| `m2b calendar events [--from <day>] [--to <day>] [--json]` | the events of some days, today without options |
| `m2b calendar add --calendar <name> --title <title> --start <start> [--end <end>] [--all-day] [--json]` | creates an event in the calendar you name |

### The radar

The radar holds what you promised (`promise`), what waits on you (`ask`) and what you wait on
(`wait`), each entry with the words it stands on. Its id comes from its kind and those words, so
the same words read twice are one entry.

| Command | What it does |
|---|---|
| `m2b cockpit go [--json] [--via tab\|command\|terminal \| --session <id>]` | to the session in your Cockpit folder (`cockpit.folder`), inside herdr: focuses the Claude Code pane that runs there, or makes a workspace `Cockpit` there and starts Claude in it; at Claude Code's question whether to trust the folder it focuses the workspace and says so; outside herdr it names the folder and that the jump needs herdr; each jump is counted with how it went and `--via`, what asked for it ([the Cockpit](cockpit.md#what-it-counts)); with `--session <id>` instead to the herdr pane of a session m2b has a file of, by the pane that session wrote down, where herdr still lists it for that session: it starts nothing and is not counted |
| `m2b radar [--topic <topic>] [--json] [--day] [--opened]` | the open entries in three lists per topic, `You promised`, `Waits on you`, `You wait on`, with the sessions on this machine that wait on you and the pull requests that wait on your review under `Waits on you` and your own open pull requests under `You wait on`, each under the topic whose `Repository:` line names its repository (those of GitHub read with `gh`, which `radar.github` turns off, and those of a Bitbucket Data Center where `radar.bitbucket_url` names one, which `radar.bitbucket` turns off: [the radar](radar.md#pull-requests)), then the sources not read and why (`github` with `gh not found`, `gh not logged in`, `gh failed` or `turned off`, `bitbucket` with one of [its reasons](radar.md#a-bitbucket-data-center)); a request names the sources not yet read past it, where you may have answered; each pull request says whether it is `older`, untouched for 30 days; `--json` says under `sweep` whether a sweep runs and how the last one ended; `--json --day` adds the day: your tasks due by it, its events and the follow-ups due, and keeps the answer for the tab's first lines in `radar-day.json` in m2b's state folder, for you alone; `--opened`, with `--json --day`, counts the tab `Cockpit` opened, as the tab asks once an opening |
| `m2b radar list [--include-closed] [--json]` | the open entries with their ids |
| `m2b radar add --kind <kind> --who <who> --text <text> --quote <words> (--source <source> --at <time> \| --capture <file>) [--topic <topic>] [--due <day>] [--follow-up <day>] [--same-as <id> \| --new] [--json]` | adds an entry and prints its id; the same words again print the id of the entry that has them. An open entry of the same kind with the same person from the same day is refused with `exists as <id>`: add the words to it with `--same-as <id>`, or a new entry with `--new`. `--confirmed` in place of `--quote` adds one on your yes, refused inside Claude Code. A promise with `--due` gets its task, or is linked to the open task whose capture holds its words; with `--capture` an entry from a capture of the inbox, as the filing does where `radar.add` is on: source `capture`, the capture's `created` as its time, refused where the words do not stand in the capture or it is a worklog note |
| `m2b radar close <id> --outcome <what became of it> [--evidence <words> --evidence-at <time>]` | closes an entry and completes its task; refused without an outcome, and inside Claude Code. A task you tick or drop closes its entry at the next read |
| `m2b radar reopen <id>` | undoes a close |
| `m2b radar edit <id> [--text] [--who] [--topic] [--due] [--follow-up]` | changes an entry; when the words were written and the words stay |
| `m2b radar due [--today <day>] [--json]` | the open waits whose follow-up day came and that were not held against their source since, or that were not held against it for three days |
| `m2b radar held <id> [--at <time>]` | notes that an open wait was held against its source and is still open |
| `m2b radar sources [--json]` | the sources `radar/sources.md` names, each with how far it was read, and the built-in ones (`session`, `tasks`, `github`, `capture`); `--json` names the file's path under `file`, each `Tools:` line it refused under `refused`, a source that names no tools and needs them under `tools_missing`, and where a sweep starts reading each source, `read_from` and `outgoing_from`: its cursor, or 30 days back where it was never read |
| `m2b radar checked <source>... --until <time> [--outgoing-until <time>] [--show]` | moves how far each source was read forward, never back; `now` is the moment it runs; `--show` shows the radar after; `--more <n>` keeps how many items the reading left for the next one; `--failed "<why>"` alone keeps why a source could not be read and moves no time; `--gap <from> <until> --reason "<why>"` keeps a window the reading could not read beside the cursor, `--gap-done <from> <until>` removes it |
| `m2b radar pending` | what a sweep found and could not file, waiting for your yes ([the radar](radar.md#where-you-see-it)): one line an item, `--json` for all fields; `keep <id>` files it as a `confirmed` entry with its words and says `kept <entry>`, `drop <id>` removes it; refused in a sweep run and in a session's shell, an item kept for a credential near it can only be dropped |
| `m2b radar sweep` | what a sweep starts from, as JSON in one answer: the time now, the sources with how far each was read, where a sweep starts reading each and the windows it could not read, and the waits to hold against their source; with `--run` it starts one sweep on its own, fenced: `claude -p /m2b:radar sweep` from m2b's folder for sweeps, with no settings of the user's own (the account's connectors load all the same), six built-in tools and an allow list of the sweep's own and the `Tools:` of each source ([the radar](radar.md#sources)); stops a run that starts with more, and says how it ended: time, turns, cost at the API price and the calls the fence denied; with `--chain` it runs such runs one after another until every source is read to its moment, at most 6 runs or 15 minutes, a line a run, and keeps how it goes in `radar-sweep.json` in m2b's state folder; `--run` and `--chain` remove a run's transcript once it ended well and those older than seven days, unless `radar.keep_sweep_transcripts` is on; with `--detach` it starts the chain in the background and returns, or names the one that runs |
| `m2b radar from-session -` | one call of a session's tool, as JSON on standard input: adds an entry on words that stand in the session, typed, pasted or in a tool's result, or on your yes, and closes one with the words that show it; off until `radar.add` is on, at most 10 entries a session |

`--source` of an entry is a heading of `radar/sources.md` as `m2b radar sources` writes it, or a
built-in source.

### Curation

| Command | What it does |
|---|---|
| `m2b curate [--force] [--detach [--json] [--after-answers]] [--today <day>]` | the curation run: without `--force` only when one is due, as a schedule calls it; `--detach` starts it in the background and says in one line whether a run started, with `--json` as data (`kind` and `message`), which is how `curate now` in the m2b pane starts one ([Curation](curation.md#when-it-runs)). `--detach --after-answers` starts one only where every proposal is answered and one is kept, which is what the pane asks for after an answer; `curation.run_after_answers` turns it off. `--refresh-all` and `--sort-facts` run now and do one more step, once ([Curation](curation.md#moving-over-an-older-distillate)). `--today <YYYY-MM-DD>` runs as on that day, for a test that lets days pass; the run is recorded on that day, so use it on a test machine only |
| `m2b curate take-over` | makes this machine the curating machine ([Several machines](several-machines.md)) |
| `m2b proposals [--json]` | what the reading of your sessions proposed and what sessions handed in, as far as it waits for your answer, and below it how many handed-in proposals wait for the next run to take them in |
| `m2b proposals keep [--all] <ids>` | files these proposals with the next curation run; `--all` leaves those a session handed in and lessons marked unsure, which you keep by id; `--every-project` keeps these lessons for one project for every project |
| `m2b proposals drop <ids>` | forgets these proposals |
| `m2b proposals add` | hands in a proposal of a session, read as one JSON object from standard input: `kind`, `text`, `quote`, `session`, optionally `due`. Off until `sessions.propose` is `true`. Refuses with one line when the quote does not stand in that session's transcript or the session worked where m2b does not read. The next curation run takes the proposal in |
| `m2b lint scan [--json]` | findings about the store: broken links, misnamed notes, conflict copies |

To pause the runs on a machine: `m2b config set curation.paused true`
([Pausing](curation.md#pausing)).

### Setup and settings

| Command | What it does |
|---|---|
| `m2b setup inspect [--store-backend <backend>] [--store-path <folder>] [--json]` | what a store folder holds, before anything is written |
| `m2b setup apply --answers <json> [--json]` | writes the setup from a JSON object of answers ([Getting started](getting-started.md)) |
| `m2b settings [--json]` | every setting of this machine, the store and the owner: its value, its default, what it does and what changes it; a list, the paths of programs and an add-on come as a count, never with what they hold; `--json` also names the group each has in the pane's settings ([Configuration](configuration.md#every-setting-in-one-list)) |
| `m2b settings set <key> <value>` | changes a switch to one of its values, such as `curation.paused true`; every other key is refused with a line that names what changes it. `radar.sources.<source> true\|false` turns a source of `radar/sources.md` on or off by its line `Off: yes` and changes nothing else in the file; refused in a sweep run |
| `m2b config get [--json] [<key>]` | the machine config, or one key such as `store.path` |
| `m2b config set <key> <value>` | sets one key of the machine config, validated first ([Configuration](configuration.md)) |
| `m2b profile get [--json] [<key>]` | the owner's profile, or one key of it |
| `m2b profile set <key> <value>` | sets one key of the profile |
| `m2b profile merge <json>` | merges a JSON object into the profile |
| `m2b distillate off [<folder>]` | no distillate, no m2b notices, routing rule or lessons at session start, and no lesson before a Bash call, in sessions in this folder and below, on this machine |
| `m2b distillate on [<folder>]` | the distillate again in this folder |
| `m2b distillate topic [--json] <name>` | the facts and current items of one topic, as the distillate holds them now, with `--json` each fact's file under `facts_with_files`; the m2b pane reads a topic's lines with it |
| `m2b distillate topics [--json]` | what every session starts with (the facts outside any topic, each with its fact file, and the current items) and each topic with its counts; the m2b pane's tab `Facts` reads it |
| `m2b addons list [--json]` | each add-on and whether it is on |
| `m2b addons on <addon>` | turns an add-on on; its setup skill does this once the add-on is set up |
| `m2b addons off <addon>` | turns an add-on off; its settings stay |
| `m2b launcher install` | writes or refreshes `~/.local/bin/m2b`. Setup and the session start keep it up to date by themselves, also after `executables.python3` in the machine config names another path; you run it when m2b says so, after moving a file of your own away from that path |
| `m2b launcher resolve <plugin>` | prints the install path of a plugin from the m2b marketplace, which is `m2b` itself, for a script or an integration of yours |

### The store's files

| Command | What it does |
|---|---|
| `m2b store check-local [--json] <paths>` | names the files among these that the sync service has not downloaded |
| `m2b store fetch [--timeout <seconds>] <paths>` | downloads them |
| `m2b store open <name>` | opens a PDF or a picture of the archive in the system's viewer, by its file name, never a path: only where its first bytes are of that kind, the file is on this machine and the session has a screen (not over SSH on a Mac; a display on Linux). Any other kind is refused with exit 2, since a viewer for it could run what it holds; the pane's `open the file` runs it |
| `m2b store edit [--keep \| --discard] [--json] <fact file>` | a copy of a fact file to edit, outside the store in this machine's state folder (`~/.local/state/m2b/edits/<name>`, readable by you only), opened in the system's text editor where the session has a screen (`open -t` on a Mac, not over SSH; `xdg-open` on Linux with a display, never `$EDITOR` or `$VISUAL`) and named by its path either way; a copy that exists opens again. Nothing under `memory/` is written. `--keep` hands a copy that differs to the inbox as an edit (`kind: edit`, `about`, `base`) and removes it, which the next curation run puts in place while the fact file is as the copy found it; a copy that does not differ is removed and nothing kept, an emptied one is not kept (exit 1), and with no copy `--keep` ends with exit 1. `--discard` drops the copy, also once its fact file is gone. A path, a lesson, `MEMORY.md`, a note's name or a name without `.md` end with exit 2; a name `memory/` does not hold, a fact file not downloaded or a run under way with exit 1, and no copy is made |

### What m2b calls itself

These are listed by `--help`, but the plugin is their caller.

| Command | Who calls it |
|---|---|
| `m2b band [--tasks-only] [--session <id> [--session-only]] [--json]` | the band, for what its row and the pane show, the editing copies not kept among it (`edits_not_kept`); with `--session`, also what m2b gave that session, and with `--session-only` nothing else |
| `m2b refresh due [--json]` | the refresh step, for the memory lines past their day |
| `m2b lint fix [--json]` | the lint step; it runs only inside a curation run |
| `m2b curate model --skill <plugin:skill> --allow <rule>` | the worklog add-on's step in a curation run, for its fenced model step. Run by hand it starts that step on its own, with the tool rules you give it, outside a run |
| `m2b curate report --step <name> --kind <kind> --text <text>` | a model step, to hand a finding to its run |

The commands of the curation run's own steps (`m2b ingest ...`, `m2b harvest`, `m2b journal`) and
`m2b hook <name>` are left out of `--help`. Those among them that move or edit store files refuse
to run outside a curation run; the hooks run at a session start. The prompt hook and the hook before each Bash call run commands of their own, `m2b-prompt-hook` and
`m2b-tool-hook`. The worklog add-on has a command of its own, `m2b-worklog` ([Worklog](addons/worklog.md)).

## Exit codes

| Code | Meaning |
|---|---|
| 0 | success, also when there was nothing to do |
| 1 | the command ran and found a problem you must act on |
| 2 | a usage or configuration error, m2b not set up among them |
| 3 | a backend could not be reached: the store, the task list, the calendar or the model |
| 4 | a capture could not be written, so nothing was saved |

A session hook always exits 0, so it can never block a session start.
