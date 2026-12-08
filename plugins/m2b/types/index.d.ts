export type BandCandidate = { id: string; title: string }

/** A part of a changed facts line: kept, added or removed, word by word. */
export type BandChangePart = { text: string; change: 'same' | 'added' | 'removed' }

/** A change of the facts the open review names: its fact file, what it is about, and the line in parts. */
export type BandFactChange = { kind: string; file: string; topic: string; parts: BandChangePart[] }

/**
 * The open review task: its findings, every paragraph of its notes. `told` are the paragraphs
 * `changes` and `copies` stand for, which the band leaves out when it draws; the findings stay
 * whole, so a session of an older band that reads this shared answer still shows them. All three
 * are absent from a core before 0.3.3.
 */
export type BandReview = {
  id: string
  title: string
  findings: string[]
  told?: string[]
  changes?: BandFactChange[]
  copies?: { path: string; captures: number }[]
}

/** One of the owner's own tasks due today or overdue. */
export type BandDueTask = { id: string; title: string; overdue: boolean }

/**
 * Where the band stands: above the prompt and always there, at the end of the hint line below the
 * prompt, or above the prompt only while it has something to say.
 */
export type BandPlace = 'above' | 'below' | 'waiting'

/**
 * Where the band stands and what it shows of the tasks due and of the topics, as the machine's `band`
 * settings say. `place` is null where the config names none: the band then picks it by its surface.
 */
export type BandShows = { place: BandPlace | null; dueTasks: 'off' | 'count' | 'list'; topics: boolean }

export type BandSnapshot = {
  candidates: BandCandidate[]
  review: BandReview | null
  error: string | null
  /** The tasks due today or overdue, whatever the band shows of them. Absent where the core named none: not known, which is not none due. */
  due?: BandDueTask[]
  /** Absent where the core's answer named no settings this band knows: the band then shows what a machine without an entry shows. */
  shows?: BandShows
}

/**
 * How m2b itself stands, from the status part of the band's answer: `curation` is the line about
 * the inbox and the last curation run while nothing is wrong with them, null where there is nothing
 * to say; `troubles` are the things that are wrong, each a sentence with its reason. `curates`
 * says whether this machine runs curation for the store, null where m2b could not tell;
 * `isCurating` while a run is under way. The name of the machine that curates is a setting's
 * value and is not held here: this is kept in the session's state, which every plugin can read.
 */
/** What others wait for, from the radar in the store, as counts and never who. */
export type BandOthers = { asks: number; promisesDue: number; followUpsDue: number; pending: number }

export type BandHealth = {
  curation: string | null
  troubles: string[]
  curates: boolean | null
  isCurating: boolean
  // The lessons the owner kept, where there are any; a band before them shared its answer without.
  lessons?: LessonStanding[]
  // How many editing copies of fact files on this machine differ and are not kept; a count, never a file's name. Absent from a core before the copies.
  editsNotKept?: number
}

/**
 * How a lesson the owner kept does since it was kept, as `m2b status` counts it: `correctedAgain`
 * is null where the counts could not be read; `fired` and `calls` are there for a lesson about a
 * command only, and count on this machine.
 */
export type LessonStanding = {
  name: string
  kind: string
  kept: string
  correctedAgain: number | null
  fired?: number
  calls?: number
  /** The day of the last run that counted a correction of it, `YYYY-MM-DD`; absent where none did. */
  lastCorrected?: string
  /** What the owner asked of it that waits for the next run: a drop, or a lesson kept in its place. */
  waits?: 'drop' | 'rewrite'
  /** Corrected lately or often, as `m2b status` judges it: a lesson that does not work yet. */
  marked?: boolean
}

/** What a press on keep or drop asks the task list for. */
export type BandSettle = 'complete' | 'drop'

/** What a press on `keep for every project` asks for: a lesson proposed for one project, kept for every project. */
export type KeepForEveryProject = 'every-project'

/** What a press on the pane's button for the session's folder asks: the distillate off there, or on again. */
export type FolderSwitch = 'off' | 'on'

/** What a press on `curate now` asks for: one curation run, started in the background. */
export type CurateNow = 'curate'

/** What Enter in the overview's field `note` asks for: its text written as a capture. The text is never in a press. */
export type NoteKeep = 'note'

/** What Enter in the field `what is right` of a fact file's view asks for: its text written as a correction of that file. The text is never in a press. */
export type CorrectFact = 'correct'

/** What a press on `keep the edit` or `discard` in a fact file's view asks for: the editing copy kept for the next run, or removed. The file is never in a press. */
export type EditCopy = 'keep the edit' | 'discard'

/** A press in the tab `Tasks` that changes a task of the owner's: a new title, or a new day. */
export type TaskChange = 'rename' | 'redate'

/** A press in the tab `Cockpit` that closes an entry with the words typed in its field `outcome`. The words are never in a press. */
export type RadarClose = 'close'

/** A press in the tab `Cockpit` that turns `radar.add` on for this machine, as a press on its value in the settings does. */
export type RadarTurnOn = 'turn on'

/** A press in the tab `Cockpit` that sets `radar.sweep` to `daily` for this machine, as a press on its value in the settings does. */
export type RadarSweepDaily = 'set daily'
/** A press on `this folder`, which sets `cockpit.folder` to the session's own folder. */
export type CockpitFolderSet = 'set the folder'

/** A press in the tab `Cockpit` that starts a sweep of the owner's sources in the background, as `m2b radar sweep --detach` does. */
export type RadarSweep = 'sweep'

/** A press in the tab `Cockpit` that keeps or drops an item a sweep could not file. Who, what and its words are never in a press. */
export type RadarPending = 'keep' | 'drop'

/** What a press on `drop` in the view of the lessons asks for: the next run removes the lesson. */
export type LessonDrop = 'drop lesson'

/** The day below the overview's field `note`: none, or the day a task for the note is due. */
export type NoteDay = 'none' | 'today' | 'tomorrow' | 'week'

/**
 * Why a press on `curate now` started no run: a run is under way, another machine curates the
 * store, `store.json` is not on this machine, or the command failed or answered something else.
 * Which of these it is, and never the command's sentence, which can name a machine or a folder.
 */
export type CurateRefusal = 'running' | 'not-curating' | 'not-downloaded' | 'failed'

/**
 * A press on a row: `waiting` while undo can still take it back and nothing is written, `writing`
 * from the write until the reload after it has landed, at the latest until `deadlineMs`. The row
 * offers nothing else meanwhile. `token` tells one press from a later one on the same row. `ids`
 * are the proposals a press on keep all stands for: those the pane showed when it was pressed.
 */
export type BandPress = {
  action: BandSettle | KeepForEveryProject | FolderSwitch | CurateNow | NoteKeep | CorrectFact | EditCopy | TaskChange | RadarClose | RadarTurnOn | RadarSweepDaily | CockpitFolderSet | RadarSweep | RadarPending | LessonDrop
  phase: 'waiting' | 'writing'
  token: string
  deadlineMs?: number
  ids?: string[]
}

/**
 * What a reading of the sessions proposed for the memory, or a session handed in by itself, with
 * the words it stands on and the day they were written.
 */
export type BandProposal = {
  id: string
  kind: string
  text: string
  quote: string
  day: string
  topic: string | null
  due: string | null
  /** Where the quote stands in the session: `typed` when absent, or something else, such as `pasted`. */
  source?: string
  /** The tool whose result holds the quote, where the source is `tool`. */
  tool?: string | null
  /** Who proposed where it was no reading: `session` for a proposal a session handed in. */
  by?: string | null
  /** For a lesson: its kind, whom it is for, the words of a command it fires on, and the same correction said again. */
  lesson?: BandLesson | null
}

/** What a proposed lesson carries beside its text, as `m2b band --json` names it. */
export type BandLesson = {
  kind: string
  target: string
  words: string[]
  quote: string
  at_source?: BandAtSource | null
  // The kept lesson this one takes the place of, where every session's start is past its target.
  replaces?: string | null
  // The reading could not tell whether the correction holds beyond its task; absent from an older core.
  unsure?: boolean
}

/** What a source a lesson is kept at says: `fix` replaces `line` (or adds, without one) with `wording`; `stated` names the line that says it. */
export type BandAtSource = { verdict: string; file: string; line: string | null; wording: string | null }

/**
 * The proposals that wait for keep or drop, as `m2b band --json` names them, how many answers
 * wait for the next curation run, and how many proposals sessions handed in wait for a run to
 * take them in: their number alone, never a word of them, and null where m2b could not count
 * them, which is not none. `error` is why m2b could not look; nothing is listed then.
 */
export type BandProposals = { waiting: BandProposal[]; answered: number; handedIn: number | null; error: string | null }

/** The last curation run, as `m2b band --json` reports it under `status.run`; times as written, with their offset. */
export type BandRun = {
  state: string
  startedAt: string | null
  finishedAt: string | null
  message: string | null
}

/** One line of `m2b search` that holds the text. */
export type SearchHit = { path: string; line: number; text: string }

/**
 * A search the pane shows: the text, its first hits and how many there are, and how many files it
 * could not search; `wholeWords` when only whole words were matched (absent in a search kept before).
 */
export type PaneSearch = {
  query: string
  hits: SearchHit[]
  total: number
  evicted: number
  unreadable: number
  wholeWords?: boolean
}

/**
 * What the m2b pane shows beside the view it starts in, which is the one without a value: the last
 * curation run, a search, the proposals from the sessions, or one topic. A topic's lines are not
 * part of this value: the session's state is one every plugin can read, so the module that draws
 * the lines holds them. `press` tells this opening of the topic from an earlier one, and `isRead`
 * turns true when m2b has answered, which draws the pane again. The settings are held the same
 * way: this value never says what a setting holds. `aside` is the group the view shows in place of
 * the choices, one the view keeps behind one row, by the name and the title the core gave it, and
 * null for the choices; `drawn` counts up when what the module holds changed, which draws the pane
 * again. A source a fact rests on names in `from` the opening of the fact file it was shown from,
 * which is where its way back leads; `from` is null for a note a current item names, which has no
 * fact file above it and leads back through the seven tabs.
 */
export type PaneView =
  | { kind: 'review' }
  | { kind: 'search'; search: PaneSearch }
  | { kind: 'proposals' }
  | { kind: 'topic'; press: string; isRead: boolean }
  | { kind: 'tasks'; press: string; drawn: number }
  | { kind: 'cockpit'; press: string; drawn: number }
  | { kind: 'facts'; press: string; drawn: number }
  | { kind: 'fact'; press: string; drawn: number }
  | { kind: 'source'; press: string; from: string | null; drawn: number }
  | { kind: 'settings'; press: string; aside: { name: string; title: string } | null; drawn: number }
  | { kind: 'lessons'; drawn: number }

/**
 * A topic whose facts m2b gave this session, with the facts lines and current items its block held
 * then; null where an m2b before the counts noted the name alone.
 */
export type SessionTopic = { name: string; facts: number | null; current: number | null }

/**
 * What m2b gave this session since its last start, as `m2b band --json --session <id>` names it.
 * `id` is the session that was asked about, null where the session could not name itself: after
 * `/clear` the session goes on under another id, and this is then no longer about it. `known` is
 * false for a session this machine holds no note of, which is not "given nothing".
 * `atStart` is how the start printed the distillate (`whole`, `cut`, `none`), `offUnder` the folder
 * the distillate is turned off under now, `folder` the session's own folder as m2b looked at it,
 * null from a core that does not name it (absent in an answer kept before). `error` is why m2b
 * could not look; nothing else is said then.
 */
export type BandSession = {
  id: string | null
  known: boolean
  topics: SessionTopic[]
  atStart: string | null
  offUnder: string | null
  folder?: string | null
  /** In the Cockpit folder, how many open entries the session holds of the radar and whether changes still come; null where it was given none. */
  cockpit?: { entries: number; changes: boolean } | null
  error: string | null
}

/** The notes a session wrote through the mod's command and tool, with the id of that session. */
export type SessionNotes = { session: string | null; count: number }

declare module 'claude-code' {
  /**
   * The arguments of the tools the mod registers. Without them a hook on one of the tools is
   * refused wherever the types in the plugin's folder declare the MCP tools of a session: once one
   * tool is declared, a name that is not declared is no tool.
   */
  interface McpToolInputs {
    mcp__m2b__note: { text: string; follow_up?: string; quiet?: boolean }
    mcp__m2b__search: { terms: string[]; question_language: string; whole_words?: boolean }
    mcp__m2b__propose: { kind: string; text: string; quote: string; due?: string }
    mcp__m2b__radar: {
      action: 'add' | 'close'
      kind?: string
      who?: string
      text?: string
      quote?: string
      topic?: string
      due?: string
      follow_up?: string
      confirmed?: boolean
      id?: string
      outcome?: string
      evidence?: string
      source?: string
      at?: string
    }
  }

  interface PluginState {
    m2b: {
      bandSnapshot: BandSnapshot | null
      /** Why the band's `open` showed no pane; cleared by the next prompt. */
      bandNotice: string | null
      /** What m2b said to the last press on a candidate, a question or the review that wrote nothing; cleared by the next such press and the next prompt. */
      rowNotice: string | null
      /** How m2b itself stands, from the same answer as the band; null until it is read. */
      bandHealth: BandHealth | null
      /** What others wait for, from the same answer as the band; null until it is read. */
      bandOthers: BandOthers | null
      /** The rows pressed in this session, by task id. */
      bandPresses: Record<string, BandPress>
      /** Set while this session runs the band of another m2b version than the one installed. */
      bandVersionNotice: string | null
      /** The last curation run, from the same answer as the band; null until it is read. */
      bandRun: BandRun | null
      /** The proposals from the sessions, from the same answer as the band; null until it is read. */
      bandProposals: BandProposals | null
      /** What m2b said to the last answer to a proposal it refused or could not write; cleared by the next prompt. */
      bandProposalsNotice: string | null
      /** What the m2b pane shows; null for the view it starts in. */
      paneView: PaneView | null
      /** What m2b gave this session, from this session's own question; null until it is answered. */
      bandSession: BandSession | null
      /** The notes this session wrote through the mod; null before the first. */
      sessionNotes: SessionNotes | null
      /** Why the last press on the folder's button wrote nothing; cleared by the next press on it and the next prompt. */
      sessionNotice: string | null
      /** Why the last press on `curate now` started no run; cleared by the next press on it and the next prompt. */
      curateNotice: CurateRefusal | null
      /** The start of the last failed run this session was shown, so it is shown once. */
      bandToastedRun: string | null
      /** The words of each prompt the person submitted in this session, the newest last. */
      ownPrompts: string[][]
      /** The day chosen below the overview's field `note`; what is typed there is never kept in the state. */
      noteDay: NoteDay
    }
  }
}
