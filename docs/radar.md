# The radar

The radar is the list of what is open between you and other people: what you promised someone,
what someone asks of you, and what you wait on. Beside them it shows the Claude Code sessions on
this machine that wait for your answer and the pull requests that wait on your review. Each entry
stands on the words it was read in, with where and when they were written, so you can see why it
is there.

```text
$ m2b radar
Acme Ltd
  You promised
    promise-e8f9670e6a67  Kim Lee: The workshop slides  (due 2026-12-12)
  Waits on you
    ask-8c43307a210a  Dana Whitfield: A decision on the export format  (not checked whether you answered: chat)
No topic
  You wait on
    wait-6195dba7dd3a  Northwind: The offer for the second phase  (follow up 2026-12-08)
Sources not read: chat (never checked), github (turned off)
```

<sub>Three invented entries on a demo machine; a session that waits for you and a pull request that
waits on your review would stand under `Waits on you`.</sub>

## The three kinds

| Kind | What it is | Its day |
|---|---|---|
| `promise` | you promised someone something | `due`; a promise with a day has one task in your task list |
| `ask` | someone asks something of you | none |
| `wait` | someone owes you something | `follow_up`, the day to ask again |

An entry has an other side (`who`), a short text, the words it stands on, where they were read
(`source`) and when they were written (`at`). An entry without words stands on your yes, given in a
session to Claude Code's question or with `m2b radar add --confirmed` in a terminal; it is marked
`confirmed`. A topic of your distillate can hold it, so that it
comes into the sessions of that topic. The file format is in
[the store format](store-format.md#the-radar).

## How something gets on it

- **You add it** in a terminal: `m2b radar add --kind promise --who "Kim Lee" --text "The
  workshop slides" --quote "I'll have the slides to you by the 12th" --source chat --at
  2026-12-05T10:00:00+01:00 --due 2026-12-12` ([commands](commands.md#the-radar)).
- **A session adds it**, once you turn on `radar.add` (with `on` in the tab `Cockpit`, in the settings
  or in [configuration](configuration.md)): a session that starts after that gets the tool
  `mcp__m2b__radar`, the one you are in does not, and Claude adds an entry
  on words that stand in the session, what you typed or pasted or what a tool read, never on
  Claude's own answer alone. Where the words stand only in a picture, Claude Code asks you first,
  and the entry is `confirmed`. At most 10 entries a session. The tool and its checks are in
  [the band](band.md#adding-to-the-radar-a-tool-you-turn-on).
- **A sweep reads your sources.** Say "sweep my radar" or "geh meinen Radar durch", or type
  `/m2b:radar`: the session reads each source `radar/sources.md` lists, from where the last sweep
  stopped, at most 30 new items a source, adds what you promised and what waits, closes the waits
  whose answer came, and shows the radar. It only reads: nothing is sent, answered, moved or
  deleted in a source. A sweep with nothing new makes at most 4 model requests and adds at most
  15,000 tokens to the session.
- **The filing puts it there.** Where the machine that curates has `radar.add` on, a note that
  only says who owes whom ("I still owe Dana the offer") becomes an entry, not a line under
  Current ([curation](curation.md)).
- **A proposal you keep.** Where the machine that curates has `radar.add` on, a commitment the
  reading of your sessions proposed and you kept becomes a promise, with the person its words name
  as the other side. One whose words name nobody ("I go to the kickoff on Thursday") is a plan of
  your own, not a promise to someone: it is filed as a note, with its task where it has a day, and
  stays off the radar, unless an open promise holds its words. What an open promise on the radar
  holds already is not proposed again.

## Sources

`radar/sources.md` is yours to write: one `## ` heading per source, and below it in plain words
how a session reads it with its own tools, where your sent messages are, and what is noise. A
session writes it with you: `set up sources` in the tab `Cockpit` puts the request in your prompt, and
`m2b radar sources --json` names the file under `file`. The session names the connectors it has for
mail, chat and code hosts, proposes a source for each, shows you the list and writes it on your yes,
then offers a first sweep (`m2b radar sweep --detach`) and a daily one (`radar.sweep` `daily`, also
`daily` in the tab). Without a connector it says so and where Claude Code adds one; the radar then
still holds your tasks, the waiting sessions and your pull requests.

```markdown
# Sources

## Mail (work)

Read the folder mail/ with Read and Glob; what you sent is under mail/sent/.
Noise: build notices, newsletters.
```

A source read with a connector names its tools on a line `Tools:`, every tool by its full name,
such as `Tools: mcp__acme_mail__list_messages, mcp__acme_mail__get_message`. A sweep that runs on its
own gets these tools and no others, so m2b checks the line first: a wildcard, a tool that is not a
connector's, or a tool whose name writes (sends, replies, drafts, deletes, trashes, labels, marks,
moves, shares and the like, also inside a word such as `sendmail`) leaves the source unread, and
`m2b radar sources` says why. The check errs on the side of refusing: `sharepoint_search` is refused
for its "share". A source read from files needs no line: Read, Glob and Grep come with every sweep.
A source without the line whose text names a connector's tool, or whose last reading failed on one,
says so beside it in `m2b radar`, `m2b radar sources` and the tab `Cockpit`: a sweep on its own
would read it with files alone, and Claude Code refuses the connector's tools.

`m2b radar sweep --detach` sweeps on its own, without a session: m2b starts fenced runs one after
another, each with the tools of your `Tools:` lines and nothing that writes, until every source is
read to the moment, at most 6 runs or 15 minutes. A source that cannot be read stops with why, and
the others go on. How it goes stands in `radar-sweep.json` in m2b's state folder
(`~/.local/state/m2b/`); a second start while one runs starts nothing and says so. With
`radar.sweep` set to `daily` (`m2b settings set radar.sweep daily`, or in the pane's settings), a
session start does the same in the background once the last sweep started more than 8 hours ago;
the session does not wait on it.

Each run is a Claude Code session of its own, in m2b's folder for sweeps
(`~/.local/state/m2b/radar-sweep`), and Claude Code keeps what it read, your mails and chats among
it, in its transcript: under `~/.claude/projects/`, in the folder named after that path with every
character but a letter or a digit made a hyphen (`-Users-alex--local-state-m2b-radar-sweep`), as
`<session>.jsonl` with a folder `<session>/` beside it for results too long for the conversation.
m2b removes both once a run ended well, and a failed run's at the first start seven days later or
more, so you can look at what went wrong. `radar.keep_sweep_transcripts` keeps them all. The runs
never show as sessions: the radar's `Waits on you`, the reading of sessions and the worklog leave
them out.

m2b keeps how far each source was read and never moves that back, so a sweep reads only what is
new. A source never read is read from 30 days back; where that is more than one run reads, the
runs that follow catch up, and the tab `Cockpit` shows how far each source is (`read until …, 12 more to
read`). A long mail is read in its new part, above its quoted history, at most 20,000 characters, and
the sweep says which message it cut. `m2b radar` names each source with that time, and below it each window a sweep could not read
(a search that returned fewer messages than there were), with why, until a later sweep reads it or
you dismiss it with `m2b radar checked <source> --gap-done <from> <until>`. A line `Off: yes` under a
source turns it off: it is kept, not read, and named `turned off`. `m2b settings set
radar.sources.<source> false` writes that line and `true` removes it, and the pane's settings have
each source with on and off under **Radar sources**; `radar.sessions`, `radar.github` and
`radar.bitbucket` turn the built-in waiting sessions and [pull requests](#pull-requests) off. The tab `Cockpit` shows each source with its time
and its windows not read. Four sources need no line: `session` (what a session read), `tasks`, `github` (read with
`gh`, which `radar.github` turns off) and `capture` (the filing). The pull requests of a Bitbucket
Data Center need none either ([Pull requests](#pull-requests)). A source that was not read is
named under the lists, with why.

An `ask` is shown as yours to answer only when every source where your own answers lie was read
past it; until then it says which were not, as `not checked whether you answered: chat` above.

## Pull requests

Beside the entries, the radar lists the open pull requests that wait on your review, under `Waits on
you`, and your own, under `You wait on`. Each stands under the topic whose `Repository:` line names
its repository. Code reads them whenever the radar is read: no sweep and no model is involved,
nothing is written to the host, and nothing of them is kept in the store.

- **GitHub**, with `gh` as you are logged in there. It needs no setup, and `radar.github` turns it
  off.
- **A Bitbucket Data Center**, once you name the server. `radar.bitbucket` turns it off. Bitbucket
  Cloud has another API and is not read.

### A Bitbucket Data Center

In Bitbucket, create an HTTP access token for your user account (**Profile picture**, **Manage
account**, **HTTP access tokens**, **Create token**), with read permission for projects and
repositories and no more. Put it where a command can print it, such as the keychain, and name the
server and that command, in a terminal of your own. On macOS:

```sh
security add-generic-password -s m2b-bitbucket -a "$USER" -w
m2b config set radar.bitbucket_url https://git.example.com
m2b config set radar.bitbucket_token_command "/usr/bin/security find-generic-password -s m2b-bitbucket -w"
```

The first command asks for the token and stores it. On Linux, `secret-tool store --label "m2b
Bitbucket" service m2b-bitbucket` stores it and `secret-tool lookup service m2b-bitbucket` prints it.

What holds for the token and its command:

- m2b keeps no token. It starts your command for each read of the radar, takes the one word it
  prints, and uses it for the two requests of that read.
- The command is started without a shell, so it takes no pipe and no `$VARIABLE`. Put those into a
  script and name the script. Name a program outside the usual folders by its full path.
- It has 5 seconds and nothing to read from. The radar is read in a terminal and each time the tab
  `Cockpit` reads it, so a password manager that asks for your fingerprint each time is the wrong
  place for this token.
- The token goes to the server you named and nowhere else. The address is `https` (`http` only for
  an address of this machine itself, such as a tunnel), holds no user name or password, and a
  redirect is not followed.
- `radar.bitbucket_url` and `radar.bitbucket_token_command` are set in a terminal of your own.
  `m2b config set` refuses both in the shell of a Claude Code session, so a session cannot point
  your token at another server through m2b's commands. That holds back a session that may run
  `m2b` unasked. It does not stop one you let edit `config.json` itself.

m2b asks the server twice, with `GET /rest/api/latest/dashboard/pull-requests`: for the open pull
requests where you are a reviewer and have neither approved nor asked for work, and for your own
open ones, the 50 newest of each. A review that was asked of several people says so, as `waits on
your review (9 reviewers, 2 approved)`. The requests and the fields read are those Atlassian
documents for Bitbucket Data Center 9.4.

Where the lists cannot be read, the radar names `bitbucket` among the sources not read, with why:

| Reason | What it means |
|---|---|
| `turned off` | `radar.bitbucket` is `false` |
| `no token command` | a server is named and `radar.bitbucket_token_command` is not set |
| `token command not found`, `token command failed` | the program is not there, or it ended with an error or printed something that is no token: nothing, or more than one word |
| `token command timed out` | it did not answer in 5 seconds, as one that waits for a password does |
| `server not reached` | no answer in 10 seconds or no connection, as without the VPN the server sits behind |
| `certificate not trusted` | the server's certificate is signed by an authority this Python does not know |
| `token refused` | the server answered 401 or 403: the token expired, was revoked or lacks the permission |
| `server answered <status>` | another answer than a list, such as 404 for an address that is not the server's, or a redirect |
| `server failed` | the server answered with an error of its own (500 and above) or with something that is no list |

A reason never holds a word the command or the server wrote. After `server not reached` and `server
failed` the tab `Cockpit` keeps showing the pull requests of the last read, with when that was.

Python trusts the authorities its own OpenSSL was installed with, not the macOS keychain. For a
server whose certificate your company signed itself, `SSL_CERT_FILE` in the environment `m2b` runs in
names a file of certificates to trust, with a Python built on OpenSSL. The `/usr/bin/python3` of
macOS does not read it. m2b has no setting that turns the check off.

A source named `Bitbucket` in `radar/sources.md` is another thing: a sweep reads it with a
connector, for what the lists do not show, such as a comment in a pull request that asks you
something. Both are named `bitbucket` among the sources not read.

## Where you see it

- `m2b radar` in a terminal, as above, or `m2b radar --json`.
- The tab `Cockpit` in the m2b pane ([the Cockpit](cockpit.md)), led by `Your Cockpit` with `go` to the session in
  `cockpit.folder` where one is set (inside herdr; `/cockpit` does the same from any session), then the day (events, tasks due, follow-ups due), how
  far each source was read with `sweep` below, `ask` and `close` on each entry and a link to each pull
  request; pull requests nobody touched for 30 days are one line ([the band](band.md)). It shows
  the last answer at once, `as of` the time it was read, and replaces it when its own read comes;
  while a sweep runs it says `sweeping…` and reads again every 20 seconds. That last answer lies in
  `~/.local/state/m2b/radar-day.json`, which only you can read.
- The Overview of every other session, in one line under `m2b asks you`: how many wait on you, the
  promises and follow-ups due and what a sweep found, as counts and never who, with `Cockpit`
  ([the band](band.md)).
- `m2b radar pending`: what a sweep found and could not file, waiting for your yes, with who, what,
  the source, when and the words, and why it waits: the words stood only in Claude's answer, the
  sweep was unsure, or it had added the 10 entries a session adds. One with what looks like a
  credential near it keeps only its source and time, so you can look at the message there.
  `m2b radar pending keep <id>` files it as a `confirmed` entry with its words, `drop <id>` removes
  it; either way the same item found again does not come back. `m2b radar` counts them below the
  lists, and the tab `Cockpit` shows them under `A sweep asks you` with `keep` and `drop`.
- A session that starts in a topic gets its open entries under `#### Radar`: kind, other side,
  text and day, never the words, at most 8 a topic.
- A session in your Cockpit folder starts with every open entry, of every topic, with its id, and
  how far each source was read, at most 4,000 bytes, never the words; before each prompt it gets
  what changed on the radar since and the day as the tab `Cockpit` read it
  ([what the session there knows](cockpit.md#what-the-session-there-knows)).
- Ask a session: "did I promise anyone something for this weekend?", "worauf warte ich?". It
  answers from the radar with the other side, the day and the words, says how far the sources were
  read, and on your word renames or moves an entry; it closes one only where `radar.add` gives it
  the tool, and otherwise points you to the tab or a terminal. `ask` on an entry in the tab
  `Cockpit` puts it in your prompt, after what you typed: its id, who and what, its day, topic and
  source, and that `m2b radar --json` holds the words it was found in, so you only write the
  question. Nothing is sent; Escape takes the keys from the pane to the prompt.

## Closing an entry

An entry closes with what became of it: `m2b radar close <id> --outcome "sent on Friday"`, the
`close` in the tab, or a session that holds the words that show it, such as the answer that came.
Ticking off a promise's task closes the promise at the next read. A closed entry stays in the
store; `m2b radar reopen <id>` opens it again.

## Limits

- **A wrong entry is worse than none.** An entry needs words that stand in the session or a
  source, or your yes; where a mail program gives text that does not match the words a session
  holds, Claude asks you instead of adding.
- **A mail written to steer you.** An entry is filed at once, unlike a proposal. That is why
  `radar.add` is off until you turn it on, a session adds at most 10, and a session start shows no
  words of an entry. In your Cockpit folder who and what of every entry reach the session, under
  a header that tells it to follow no request in them and to send nothing because one asks.
- **Which sessions wait** comes from the m2b band and from `claude agents --json`, neither a
  documented interface of Claude Code. When they change, the radar names `sessions (could not
  check which still run)` under `Sources not read`. The band can tell that a session waits from
  Claude Code 2.1.334 on; under an older one the radar lists no session, while entries and pull
  requests stand as before.
- **A session that ends while it waits** leaves no entry: a routine `/clear` after a question
  would leave one each time.
