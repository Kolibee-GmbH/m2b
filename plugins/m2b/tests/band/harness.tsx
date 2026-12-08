/** The band's test world: a fake `m2b` launcher answered from memory and a session started against it. */
import { expect, mock } from 'claude-code/testing'
import type { Engine, MockClock } from 'claude-code/testing'
import type { EngineResultOf, On, ProcessRunResult } from 'claude-code'

import { tabKey } from '../../hooks/pane-tabs'
import type { Shown, TabId } from '../../hooks/pane-tabs'
import type { BandShows } from '../../types'

export const HOME = '/home/alex'
export const NOW = Date.parse('2026-03-14T17:30:00Z')
export const SESSION_ID = '0f6a3c1e-5b7d-4e2a-9c48-1d2e3f4a5b6c'
/** A machine config in which the owner turned handing in on. */
export const HANDING_IN_ON = JSON.stringify({ version: 1, sessions: { propose: true } })
export const RADAR_ADD_ON = JSON.stringify({ version: 1, radar: { add: true } })

export const ENGINES_OWN_DRAWING = 'engine'

export const BAND = {
  plugin: 'm2b',
  component: 'AbovePrompt',
  requestId: 'above-prompt',
  props: {
    hasSurvey: false,
    isCollapsed: false,
    isWorking: false,
    maxRows: 20,
    bodyColumns: 100,
    scroll: { offset: 0, bodyRows: 19 },
    view: {},
  },
} as const

/** The hint line below the prompt as the engine raises it: its own text, and no tail yet. */
export const HINT = '? for shortcuts'
// `plugin` names whose hooks the kit draws through; the engine raises the line once, for no plugin.
export const PROMPT_HINT = {
  plugin: 'm2b',
  component: 'PromptHint',
  requestId: 'prompt-hint',
  props: { isDraft: false, isWorking: false, hint: HINT },
} as const

/** The band's settings on a machine without an entry for them, as a session shares them beside the tasks it read. */
export const SHOWN_WITHOUT_ENTRY: BandShows = { place: null, dueTasks: 'count', topics: false }

/** A machine whose band is there only while it has something to say. */
export const ONLY_WHILE_WAITING: BandShows = { place: 'waiting', dueTasks: 'count', topics: false }

export type FakeTask = {
  id: string
  title: string
  notes: string
  completed: boolean
  dropped: boolean
  marker: string
}

/** A proposal from the sessions as `m2b band --json` names it; `answer` once the person kept or dropped it. */
export type FakeProposal = {
  id: string
  kind: string
  text: string
  quote: string
  day: string
  topic: string | null
  due: string | null
  source?: string
  tool?: string | null
  by?: string | null
  lesson?: {
    kind: string
    target: string
    words: string[]
    quote: string
    at_source?: { verdict: string; file: string; line: string | null; wording: string | null } | null
  } | null
  answer?: 'keep' | 'drop'
}

/** The machine the fake answers for, which curates its store. */
export const THIS_MACHINE = 'tower-1'

/** A status with nothing wrong, which clears the status line, on the machine that curates the store. */
export const STATUS = {
  curating_machine: THIS_MACHINE,
  this_machine_curates: true,
  inbox: { count: 2, evicted: 0 },
  run: { state: 'succeeded', last_succeeded_at: '2026-03-14T18:02:00+01:00' },
  backends: { tasks: { state: 'reachable', detail: '' } },
}

/** A status with something wrong, and what the status line says to it: a line that was written, not cleared. */
export const TROUBLED_STATUS = { ...STATUS, backends: { tasks: { state: 'not reachable', detail: 'no grant' } } }
export const TROUBLE_LINE = 'tasks not reachable'

/** The same on a machine that does not curate: another one does. */
export const STATUS_ELSEWHERE = { ...STATUS, curating_machine: 'tower-2', this_machine_curates: false }

/** The key of the button in the part "m2b" that starts a curation run, on the machine that curates; its `undo`; and how the button reads as a line. */
export const CURATE_NOW = 'curate:now'
export const UNDO_CURATE = 'undo:curate'
export const CURATE_NOW_LINE = '[curate now]'

/** The call that starts one curation run in the background and answers how the start went. */
export const CURATE_NOW_CALL = ['curate', '--force', '--detach', '--json']

/** The call that starts a run in the background only where the answers to the proposals call for one. */
export const AFTER_ANSWERS_CALL = ['curate', '--detach', '--after-answers', '--json']

/** An answer of `m2b curate --detach --json`: what became of the start, and the sentence the command has for it. */
export function runStart(kind: string, message: string): ProcessRunResult {
  return ok(`${JSON.stringify({ kind, message })}\n`)
}

/** The answers of the core, in its words: a run that started, and the two ways none does with `--force`. */
export const RUN_STARTED = 'a curation run started in the background (process 4711); m2b status shows how it goes'
export const RUN_UNDER_WAY = 'a curation run is already running on this machine'
export const CURATES_ELSEWHERE = 'this machine is not the curating machine; tower-2 is'

/** An open task as `m2b todos --json` lists it; `due` a day, or a day with a time, as the core writes it. */
export type FakeTodo = { id: string; title: string; notes: string; due: string | null }

/** The groups of `m2b todos --json`, by their keys; the core counts today among the next seven days. */
export type TodoGroup = 'overdue' | 'due_within_7_days' | 'later' | 'without_date'

/** The answer of `m2b todos --json`: the day the core counts as today and the open tasks in its groups. */
export type FakeTodos = { today: string } & Record<TodoGroup, FakeTodo[]>

/** The day of `NOW` as the core counts it. */
export const TODAY = '2026-03-14'

/** A topic whose facts the core gave a session, with what its block held then. */
export type FakeTopic = { name: string; facts: number | null; current: number | null }

/**
 * What the core noted of a session: its topics, how its start printed the distillate, and where the
 * distillate is off. `folder` is the session's folder as the core names it; a core from before the
 * pane's button names none.
 */
export type FakeGiven = {
  topics: FakeTopic[]
  atStart: string | null
  offUnder: string | null
  folder?: string
  cockpit?: { entries: number; changes: boolean }
}

/** A topic's lines as `m2b distillate topic --json` answers them; `files` the fact file each fact names, none where not given. */
export type FakeTopicLines = { facts: string[]; current: string[]; files?: (string | null)[] }

/** A fact every session starts with, as `m2b distillate topics --json` names it: its line, and the fact file it names or null. */
export type FakeStartFact = { statement: string; file: string | null }

/** A topic of the distillate with how many facts and current items it holds now. */
export type FakeTopicCount = { name: string; facts: number; current: number }

/** The answer of `m2b distillate topics --json`: what every session starts with, and the topics. */
export type FakeDistillate = { facts: FakeStartFact[]; current: string[]; topics: FakeTopicCount[] }

/**
 * The `m2b` launcher, answered from memory; every call is recorded, the looks at what the session
 * was given apart from the rest, in `looks`.
 */
export class FakeM2b {
  readonly calls: string[][] = []
  /** The calls that asked what the session was given, which every session makes for itself. */
  readonly looks: string[][] = []
  /** The folder each of those calls was started in, as the mod named it; undefined where it named none. */
  readonly lookFolders: (string | undefined)[] = []
  /** The project folder each of those calls was handed in `CLAUDE_PROJECT_DIR`; undefined where it was handed none. */
  readonly lookProjects: (string | undefined)[] = []
  /** The session's project root, as the engine names it; null when it cannot say. */
  root: string | null = '/home/alex/code/lumen'
  /** What the core noted of the session that asks; null as for a session it holds no note of. */
  given: FakeGiven | null = { topics: [], atStart: 'whole', offUnder: null }
  /** When set, the session part of the answer is this instead, whatever its shape. */
  sessionPart: unknown = undefined
  /** When set, the look at what the session was given fails with this as its message. */
  lookFails: string | null = null
  /** Unset, the installed core is one from before sessions: it refuses the options as an unknown argument. */
  knowsSessions = true
  /** When set, `m2b distillate off` and `on` fail with this as their message, and nothing is turned. */
  distillateFails: string | null = null
  /** The topics the distillate holds now, by name, as `m2b distillate topic` reads them. */
  topicLines: Record<string, FakeTopicLines> = {}
  /** When set, `m2b distillate topic` ends as for a store it cannot read, with this as its message. */
  topicFails: string | null = null
  /** Unset, the installed core is one from before `distillate topic`: it refuses the action. */
  knowsTopics = true
  /** Unset, `m2b distillate topic --json` answers as a core from before `facts_with_files`, without that key. */
  namesFactFiles = true
  /** What `m2b distillate topics --json` answers. */
  distillate: FakeDistillate = { facts: [], current: [], topics: [] }
  /** When set, `m2b distillate topics --json` prints this in place of its answer, whatever its shape. */
  distillatePrints: string | null = null
  /** When set, `m2b distillate topics` fails with this as its message. */
  distillateTopicsFails: string | null = null
  /** Set, `m2b distillate topics` is refused as a core from before the command refuses it. */
  distillateTopicsOlder = false
  tasks: FakeTask[] = []
  /** What `m2b todos --json` answers: the owner's open tasks, which hold none of the curator tasks. */
  todos: FakeTodos = { today: TODAY, overdue: [], due_within_7_days: [], later: [], without_date: [] }
  /** When set, `m2b todos --json` prints this in place of its answer, whatever its shape. */
  todosPrints: string | null = null
  /** When set, `m2b todos` fails with this as its message. */
  todosFails: string | null = null
  /** Task files `m2b todos --json` names as unreadable, each with its reason; it then ends with exit 1. */
  todosUnreadable: { path: string; reason: string }[] = []
  /** When set, `m2b tasks complete` fails with this as its message, and nothing is completed. */
  completeFails: string | null = null
  /** Set, `m2b tasks rename` and `m2b tasks due` fail with this. */
  changeFails: string | null = null
  /** Set, `m2b tasks due` gives the task this id, as Apple Reminders does. */
  redatedId: string | null = null
  status: unknown = STATUS
  failure: string | null = null
  /** What `m2b band --json` counts of the radar under `radar`; left out where null, as by a core before the counts. */
  radarCounts: Record<string, unknown> | null = null
  statusFails = false
  /** Whether m2b is set up on this machine: its machine config exists, else every command answers "not set up". */
  isSetUp = true
  /** Set up, but the store has no store.json yet, as on a machine whose synced store has not arrived. */
  isStoreMissing = false
  /** The launcher the core writes at its first session start after setup. */
  hasLauncher = true
  /** How long the answer to a call takes on the test clock; it is read when the call starts. */
  delayMs: (args: readonly string[]) => number = () => 0
  /** Runs before the band's answer is made, as another session would act meanwhile. */
  beforeCandidateList: (() => void) | null = null
  /** The folder the core puts its machine paths under, as it resolves `M2B_HOME`. */
  home = HOME
  /** When set, starting the launcher rejects with this, as a timeout or a launcher that cannot run does. */
  runFails: string | null = null
  /** When set, `$.fs.exists` rejects, as it does for a folder on a network location that does not answer. */
  existsFails = false
  /** What `m2b capture` was handed on standard input, one entry per call. */
  readonly captured: string[] = []
  /** When set, `m2b capture` fails with this as its message. */
  captureFails: string | null = null
  /** What `m2b capture` reports on standard error beside a saved note, as a follow-up that waits for the next run. */
  captureNotice: string | null = null
  /** What `m2b capture` was called with besides the text, one entry per call. */
  readonly captureArgs: string[][] = []
  /** The exit code of a failing `m2b capture`. */
  captureExit = 1
  /** The verdict Claude Code's own permission decision reaches for a call of a tool of the mod. */
  coreVerdict: EngineResultOf['tool.check'] = { decision: 'ask' }
  /** Its verdict for the skill's Bash command, which the mod asks about. */
  shellVerdict: EngineResultOf['tool.check'] = { decision: 'ask' }
  /** The Bash commands the mod asked Claude Code's verdict on. */
  readonly shellQuestions: string[] = []
  /** What `m2b search --json` answers: its hits, and the files it could not read. */
  searchHits: { path: string; line: number; text: string }[] = []
  searchEvicted: string[] = []
  searchUnreadable: { path: string; reason: string }[] = []
  /** When set, the surface leaves a pane undrawn, with this as the reason. */
  paneWaits: string | null = null
  /** Set, another plugin's pane is the one the surface shows, and m2b's is a tab behind it. */
  isPaneBehind = false
  /** When set, Claude Code cannot list the open panes, with this as the reason. */
  panesFail: string | null = null
  /** When set, Claude Code refuses to open a pane, with this as the reason. */
  openFails: string | null = null
  /** Set, a hook beneath the mod keeps the pane open when it is asked to close. */
  isCloseHeld = false
  /** Set, `m2b search`'s answer is cut as `$.process.run` cuts one past 4 MiB. */
  searchCut = false
  /** When set, `m2b search` fails with this as its message. */
  searchFails: string | null = null
  /** What `m2b source --json` answers for any name; `null` fails it with `sourceFails`. */
  sourceAnswer: Record<string, unknown> | null = null
  sourceFails = 'no fact file or note is named that'
  /** What `m2b source --json --viewer` answers, by the name it is handed; a name not here fails it with `sourceFails`. */
  viewerAnswers: Record<string, Record<string, unknown>> = {}
  /** When set, `m2b source --json --viewer` ends with this whatever the name, as a core that does not know the option. */
  viewerRefusal: ProcessRunResult | null = null
  /**
   * The corrections that wait in the inbox, by the fact file they are about, as `m2b source --json
   * --viewer` names them; a capture with `--about` adds one, as the core finds it in `inbox/`.
   */
  readonly corrections: Record<string, { capture: string; first_line: string }[]> = {}
  /**
   * This machine's editing copies, by the fact file they are of, as `m2b source --json --viewer`
   * names them under `edit`; `m2b store edit` makes one that does not differ, `--keep` and
   * `--discard` remove it, and a test sets `differs` or `factFileChanged` as a save in the editor or
   * a run would.
   */
  readonly edits: Record<string, { differs: boolean; factFileChanged: boolean; savedAtMs?: number }> = {}
  /** The kept edits that wait in the inbox, by the fact file they are of; `m2b store edit --keep` adds one. */
  readonly keptEdits: Record<string, string[]> = {}
  /** When set, `m2b store edit` without `--keep` or `--discard` ends with this, as a refusal; no copy is made. */
  editRefusal: ProcessRunResult | null = null
  /** When set, `m2b store edit --keep` ends with this, as for an emptied copy; the copy stays. */
  keepRefusal: ProcessRunResult | null = null
  /** Why `m2b store edit` opened no editor, as in a session without a screen; null where one opened. */
  editNotOpened: string | null = null
  /** The paths the mod looked at with `$.fs.stat`, in order. */
  readonly stats: string[] = []
  /** Set, a hook refuses every `$.fs.stat`, as one of another plugin might. */
  statRefused = false
  /** Unset, the core is one from before the copies: `m2b band --json` names no `edits_not_kept`. */
  countsEdits = true
  /** How `m2b store open` ends; how long it takes is `delayMs`'s. */
  openAnswer: ProcessRunResult = ok("opened corpus/2026/11/20261116T165634Z-cli-7198.pdf in the system's viewer\n")
  /**
   * The machine's `band` settings as `m2b band --json` names them: where the band stands, how it
   * shows the tasks due, and whether it counts the topics. Null as a core before these settings
   * answers: no `band` part, and the tasks due under `due` alone.
   */
  shows: BandShows | null = { place: 'above', dueTasks: 'count', topics: false }
  /** Unset, the installed core is one from before the band's place: its `band` part names none. */
  knowsPlace = true
  /** When set, the `band` part of the answer is this instead, whatever its shape. */
  bandPart: unknown = undefined
  /** When set, `m2b band --json` prints this in place of its answer, as a core that answers no JSON. */
  bandPrints: string | null = null
  /**
   * The tasks due today or overdue. `m2b band --json` names them under `due_by_today` whatever the
   * band shows, and under `due` too while it lists them. Null where the answer names none under
   * either key, as a core before the `band` settings answers with `band.due_tasks` off.
   */
  dueTasks: { id: string; title: string; due: string; overdue: boolean }[] | null = []
  /** The changes of the facts `m2b band --json` names for an open review; null as a core before 0.3.3 answers. */
  reviewDetails: { changes: unknown[]; copies: unknown[]; paragraphs: string[] } | null = null
  /** Set, a toast is refused, as while the session closes. */
  toastFails = false
  /** Whether the prompt box takes no text `prompt.fill` hands it. A hook cannot name the cause: Claude Code strips it. */
  fillTakesNothing = false
  // What the owner typed in the prompt box before a press fills it; `$.prompt.read` answers it.
  promptTyped = ''
  /** What a reading of the sessions proposed; null as a core that does not know proposals answers. */
  proposals: FakeProposal[] | null = []
  /** How many proposals sessions handed in wait for a run; null as a core from before the count, which leaves it out. */
  handedInWaiting: number | null = 0
  /** When set, the proposals part of the band's answer is this error, as with answers that are not downloaded. */
  proposalsError: string | null = null
  /** When set, the proposals part is this instead, whatever its shape. */
  proposalsPart: unknown = undefined
  /** When set, starting `m2b proposals keep` or `drop` fails with this, before anything is answered. */
  answerFails: string | null = null
  /** What the machine config holds, as `$.fs.read` gives it; null as a file that cannot be read. */
  machineConfigText: string | null = null
  /** The id of this session, as the engine names it; null when it cannot say. */
  sessionId: string | null = SESSION_ID
  /** The mod's own store, which outlives a session: what an earlier one kept, and what this one keeps. */
  stored: Record<string, unknown> = {}
  /** What `m2b proposals add` was handed on standard input, one entry per call. */
  readonly handedIn: string[] = []
  /** How `m2b proposals add` ends. */
  handInAnswer: ProcessRunResult = ok('handed in; go on with the task\n')
  /** What `m2b radar from-session` was handed: standard input and the variables, one entry per call. */
  readonly radarCalls: { stdin: string; env: Record<string, string> | undefined }[] = []
  /** How `m2b radar from-session` ends. */
  radarAnswer: ProcessRunResult = ok('added promise-5bcc220552a6\n')
  /** What `m2b radar --json` answers: the topics with their three lists, and the sources not read. */
  radarView: {
    topics: Record<string, unknown>[]
    not_read: { source: string; reason: string }[]
    pending?: Record<string, unknown>[]
    sources?: Record<string, unknown>[]
    day?: Record<string, unknown>
    sweep?: Record<string, unknown>
  } = {
    topics: [],
    not_read: [],
  }
  /** When set, `m2b radar --json` prints this in place of its answer, whatever its shape. */
  radarViewPrints: string | null = null
  /** When set, `m2b radar --json` fails with this as its message. */
  radarViewFails: string | null = null
  /** When set, `m2b radar close` fails with this as its message, and nothing is closed. */
  radarCloseFails: string | null = null
  /** What `m2b radar close` was handed: its arguments and the variables, one entry per call. */
  readonly radarCloses: { args: string[]; env: Record<string, string> | undefined }[] = []
  /** What `m2b radar pending keep` and `drop` were handed: their arguments and the variables, one entry per call. */
  readonly radarPendings: { args: string[]; env: Record<string, string> | undefined }[] = []
  /** When set, `m2b radar pending keep` and `drop` fail with this as their message, and nothing changes. */
  radarPendingFails: string | null = null
  /** What `m2b lesson drop` was handed: its arguments and the variables, one entry per call. */
  readonly lessonDrops: { args: string[]; env: Record<string, string> | undefined }[] = []
  /** When set, `m2b lesson drop` fails with this as its message. */
  lessonDropFails: string | null = null
  /** What `m2b lesson rewrite` was handed, one entry per call; and, when set, why it fails. */
  readonly lessonRewrites: { args: string[]; env: Record<string, string> | undefined }[] = []
  lessonRewriteFails: string | null = null
  /** What `m2b radar sweep --detach` was handed: its arguments and the variables, one entry per call. */
  readonly radarSweeps: { args: string[]; env: Record<string, string> | undefined }[] = []
  /** When set, `m2b radar sweep --detach` fails with this as its message, and no sweep runs. */
  radarSweepFails: string | null = null
  /** Each `m2b config set` with the variables it was handed; it writes the key into `machineConfigText` as the core would. */
  configSets: { args: readonly string[]; env: Record<string, string> | undefined }[] = []
  /** Where set, what `m2b config set` says when it writes nothing. */
  configSetFails: string | null = null
  /** What `m2b cockpit go --json` answers: how the jump went, in the core's words, the folder and the pane. */
  cockpitGo: Record<string, unknown> = { state: 'focused', message: 'Went to the Cockpit.', folder: '/home/alex/Cockpit', pane: 'w2-1' }
  /** When set, `m2b cockpit go` fails with this as its message. */
  cockpitGoFails: string | null = null
  /** The slash commands Claude Code lists besides the mod's own, as `$.command.list()` gives them. */
  listedCommands: { name: string; description: string; source: 'builtin' | 'plugin' | 'user' | 'mcp'; plugin?: string }[] = []
  /**
   * How `m2b settings` and `m2b settings set` end, by the words after `settings` and the variables
   * the call was handed. Unset, the
   * installed core is one from before the command: it refuses it as an unknown choice.
   */
  onSettings: ((args: readonly string[], env?: Record<string, string>) => ProcessRunResult) | null = null
  /** How `m2b curate --detach --json` ends: as the core answers a run it started, until a test says otherwise. */
  curateAnswer: ProcessRunResult = runStart('started', RUN_STARTED)
  /**
   * How `m2b curate --detach --after-answers --json` ends. Unset, as the core decides it from the
   * store: no run while a proposal waits for its answer or nothing is kept, else one.
   */
  afterAnswersAnswer: ProcessRunResult | null = null
  /** The installed core's version, as `m2b band --json` answers it. */
  version = '0.3.0'
  /** The version in the manifest of the plugin the band was loaded from; null when it cannot be read. */
  bandVersion: string | null = '0.3.0'

  get launcher(): string {
    return `${this.home}/.local/bin/m2b`
  }

  get machineConfig(): string {
    return `${this.home}/.config/m2b/config.json`
  }

  candidate(id: string, title: string): this {
    this.tasks.push({ id, title, notes: 'm2b:candidate', completed: false, dropped: false, marker: 'candidate' })
    return this
  }

  question(id: string, title: string): this {
    this.tasks.push({ id, title, notes: 'm2b:current 1a2b3c4d5e6f', completed: false, dropped: false, marker: 'current' })
    return this
  }

  review(id: string, findings: string[]): this {
    const notes = ['m2b:review\nCuration run of 2026-03-14 18:02', ...findings].join('\n\n')
    this.tasks.push({ id, title: 'm2b: review', notes, completed: false, dropped: false, marker: 'review' })
    return this
  }

  /** Adds an open task to the group `group` of the owner's list. */
  todo(group: TodoGroup, id: string, title: string, due: string | null = null): this {
    this.todos[group].push({ id, title, notes: '', due })
    return this
  }

  proposal(id: string, text: string, quote = text, fields: Partial<FakeProposal> = {}): this {
    const proposed = { id, kind: 'person', text, quote, day: '2026-03-12', topic: null, due: null, ...fields }
    this.proposals = [...(this.proposals ?? []), proposed]
    return this
  }

  /** As `m2b proposals keep` and `drop`: an unknown id answers nothing, another answer than the one that stands ends with exit 1. */
  answer(verb: string | undefined, ids: string[]): ProcessRunResult {
    if (this.answerFails !== null) {
      return fail(this.answerFails)
    }
    const known = this.proposals ?? []
    const unknown = ids.filter(id => !known.some(proposed => proposed.id === id))
    if ((verb !== 'keep' && verb !== 'drop') || unknown.length > 0) {
      return fail(`no proposal has the id ${unknown.join(', ')}; m2b proposals lists those that wait`)
    }
    const standing: string[] = []
    for (const proposed of known.filter(one => ids.includes(one.id))) {
      if (proposed.answer !== undefined && proposed.answer !== verb) {
        standing.push(`m2b: ${proposed.id} is answered with ${proposed.answer} already; that answer stands`)
      }
      proposed.answer ??= verb
    }
    return standing.length === 0 ? ok('') : { ...fail(''), stderr: `${standing.join('\n')}\n` }
  }

  /** `m2b config set [--] <key> <value>`: the value as JSON where it parses, else as text, under the key's sections. */
  private configSetAnswer(args: readonly string[], env: Record<string, string> | undefined): ProcessRunResult {
    this.configSets.push({ args, env })
    if (this.configSetFails !== null) {
      return { ...fail(this.configSetFails), exitCode: 2 }
    }
    const [key = '', written = ''] = args[0] === '--' ? args.slice(1) : args
    let value: unknown = written
    try {
      value = JSON.parse(written)
    } catch {
      // Plain text, as the core takes it.
    }
    const config = JSON.parse(this.machineConfigText ?? '{"version": 1}') as Record<string, unknown>
    const path = key.split('.')
    let section = config
    for (const part of path.slice(0, -1)) {
      const inner = section[part]
      section[part] = typeof inner === 'object' && inner !== null ? inner : {}
      section = section[part] as Record<string, unknown>
    }
    section[path.at(-1) ?? ''] = value
    this.machineConfigText = JSON.stringify(config)
    return ok('')
  }

  handle(argv: readonly string[], stdin?: string, cwd?: string, env?: Record<string, string>): ProcessRunResult {
    expect(argv[0]).toBe(this.launcher)
    const args = argv.slice(1)
    if (args[0] === 'band' && args.includes('--session-only')) {
      this.looks.push(args)
      this.lookFolders.push(cwd)
      this.lookProjects.push(env?.['CLAUDE_PROJECT_DIR'])
      return this.isSetUp ? this.sessionAnswer(args) : fail(NOT_SET_UP)
    }
    this.calls.push(args)
    if (!this.isSetUp) {
      return fail(NOT_SET_UP)
    }
    if (args[0] === 'band') {
      return this.bandAnswer(args.includes('--tasks-only'))
    }
    if (readsASource(args)) {
      if (this.viewerRefusal !== null) {
        return this.viewerRefusal
      }
      const answer = this.viewerAnswers[args.at(-1) ?? '']
      return answer === undefined ? fail(this.sourceFails) : ok(JSON.stringify(answer))
    }
    if (args[0] === 'source') {
      // A fact file read for the pane, with `--viewer`, names the corrections that wait for it.
      const name = args.at(-1) ?? ''
      const corrections =
        args.includes('--viewer') && this.sourceAnswer?.['kind'] === 'fact file'
          ? { corrections: this.corrections[name] ?? [], edit: this.editPart(name) }
          : {}
      return this.sourceAnswer === null ? fail(this.sourceFails) : ok(JSON.stringify({ ...this.sourceAnswer, ...corrections }))
    }
    if (args[0] === 'store' && args[1] === 'edit') {
      return this.editAnswer(args)
    }
    if (args[0] === 'store' && args[1] === 'open') {
      return this.openAnswer
    }
    if (args[0] === 'search') {
      if (this.searchFails !== null) {
        return fail(this.searchFails)
      }
      const evicted = this.searchEvicted.map(path => ({ path, fetch: `m2b fetch ${path}` }))
      const answer = JSON.stringify({ terms: [args.at(-1)], hits: this.searchHits, evicted, unreadable: this.searchUnreadable })
      return this.searchCut ? { ...ok(answer.slice(0, 40)), isStdoutTruncated: true } : ok(answer)
    }
    if (args[0] === 'capture') {
      if (this.captureFails !== null) {
        return { ...fail(this.captureFails), exitCode: this.captureExit }
      }
      this.captured.push(stdin ?? '')
      this.captureArgs.push(args)
      const path = 'inbox/20260314-173000-claude-ab12.md'
      const aboutAt = args.indexOf('--about')
      const about = aboutAt === -1 ? undefined : args[aboutAt + 1]
      if (about !== undefined) {
        const firstLine = (stdin ?? '').split('\n').map(line => line.trim()).find(line => line !== '') ?? ''
        this.corrections[about] = [...(this.corrections[about] ?? []), { capture: path.slice('inbox/'.length), first_line: firstLine }]
      }
      const dayAt = args.indexOf('--follow-up')
      const followUp = dayAt === -1 ? null : (args[dayAt + 1] ?? null)
      const stdout = args.includes('--json')
        ? // As the core answers: `follow_up` only for a follow-up that waits, once its task is made only `task_id`.
          JSON.stringify(
            followUp === null
              ? { path, task_id: null, follow_up: null }
              : this.captureNotice === null
                ? { path, task_id: 'T-7', follow_up: null }
                : { path, task_id: null, follow_up: followUp },
          )
        : `/home/alex/Notes/${path}`
      const result = ok(`${stdout}\n`)
      return this.captureNotice === null ? result : { ...result, stderr: `m2b: ${this.captureNotice}\n` }
    }
    if (args[0] === 'curate') {
      return args.includes('--after-answers') ? this.afterAnswers() : this.curateAnswer
    }
    if (args[0] === 'radar' && args[1] === '--json') {
      return this.radarViewAnswer()
    }
    if (args[0] === 'radar' && args[1] === 'close') {
      this.radarCloses.push({ args: [...args], env })
      return this.radarCloseFails === null ? this.closeOnRadar(args[2] ?? '') : fail(this.radarCloseFails)
    }
    if (args[0] === 'radar' && args[1] === 'pending' && (args[2] === 'keep' || args[2] === 'drop')) {
      this.radarPendings.push({ args: [...args], env })
      if (this.radarPendingFails !== null) {
        return fail(this.radarPendingFails)
      }
      this.radarView.pending = (this.radarView.pending ?? []).filter(item => item['id'] !== args[3])
      return ok(args[2] === 'keep' ? 'kept promise-9a8b7c6d5e4f\n' : `dropped ${args[3]}\n`)
    }
    if (args[0] === 'radar' && args[1] === 'sweep' && args[2] === '--detach') {
      this.radarSweeps.push({ args: [...args], env })
      if (this.radarSweepFails !== null) {
        return fail(this.radarSweepFails)
      }
      // As the core's chain does: it holds the lock and says so in its progress file from its start.
      this.radarView.sweep = { running: true, state: 'running', reason: null, started: '2026-03-14T17:30:05+00:00', updated: '2026-03-14T17:30:05+00:00' }
      return ok(`a sweep started in the background (process 4242); ${this.home}/.local/state/m2b/radar-sweep.json shows how it goes\n`)
    }
    if (args[0] === 'lesson' && args[1] === 'rewrite') {
      this.lessonRewrites.push({ args: [...args], env })
      return this.lessonRewriteFails === null ? ok(`Rewrite of ${args.at(-1) ?? ''}: for 2 days …\n`) : fail(this.lessonRewriteFails)
    }
    if (args[0] === 'lesson' && args[1] === 'drop') {
      this.lessonDrops.push({ args: [...args], env })
      if (this.lessonDropFails !== null) {
        return fail(this.lessonDropFails)
      }
      // As the core does: the status names the lesson as waiting for the next run's drop.
      // A new list of copies: a test's lessons may be constants another test reads too.
      const lessons = (this.status as { lessons?: { each?: Record<string, unknown>[] } }).lessons
      if (lessons?.each !== undefined) {
        lessons.each = lessons.each.map(lesson => (lesson['name'] === args.at(-1) ? { ...lesson, waits: 'drop' } : lesson))
      }
      return ok(`Dropped: ${args.at(-1) ?? ''}; the next curation run removes it.\n`)
    }
    if (args[0] === 'cockpit' && args[1] === 'go') {
      return this.cockpitGoFails === null ? ok(`${JSON.stringify(this.cockpitGo)}\n`) : fail(this.cockpitGoFails)
    }
    if (args[0] === 'radar' && args[1] === 'from-session') {
      this.radarCalls.push({ stdin: stdin ?? '', env })
      return this.radarAnswer
    }
    if (args[0] === 'proposals' && args[1] === 'add') {
      this.handedIn.push(stdin ?? '')
      return this.handInAnswer
    }
    if (args[0] === 'proposals') {
      return this.answer(args[1], args.slice(2))
    }
    if (args[0] === 'distillate' && args[1] === 'topic') {
      return this.topicAnswer(args.at(-1) ?? '')
    }
    if (args[0] === 'distillate' && args[1] === 'topics') {
      return this.distillateAnswer()
    }
    if (args[0] === 'settings') {
      const stderr = "usage: m2b [-h] [--version]\nm2b: error: argument command: invalid choice: 'settings'\n"
      return this.onSettings === null ? { ...fail(''), exitCode: 2, stderr } : this.onSettings(args.slice(1), env)
    }
    if (args[0] === 'distillate') {
      if (this.distillateFails !== null) {
        return fail(this.distillateFails)
      }
      // As the core: off under the folder it was handed, on again for that folder.
      this.given = this.given === null ? null : { ...this.given, offUnder: args[1] === 'off' ? (args.at(-1) ?? null) : null }
      return ok('')
    }
    if (args[0] === 'todos') {
      return this.todosAnswer()
    }
    if (args[0] === 'config' && args[1] === 'set') {
      return this.configSetAnswer(args.slice(2), env)
    }
    if (this.failure !== null) {
      return fail(this.failure)
    }
    const [, verb, ...rest] = args
    const id = rest[0] === '--' ? rest[1] : rest[0]
    if (verb === 'complete' && this.completeFails !== null) {
      return fail(this.completeFails)
    }
    if (verb === 'complete' && this.completeTodo(id)) {
      return ok('')
    }
    if (verb === 'rename' || verb === 'due') {
      return this.changeTodo(verb, id, rest.at(-1) ?? '')
    }
    const task = this.tasks.find(open => open.id === id)
    if (task === undefined) {
      return fail(`no task with id ${id}`)
    }
    task.completed = true
    task.dropped = verb === 'drop'
    return ok('')
  }

  /** As `m2b radar --json` answers. */
  radarViewAnswer(): ProcessRunResult {
    if (this.radarViewFails !== null) {
      return fail(this.radarViewFails)
    }
    return ok(this.radarViewPrints ?? `${JSON.stringify(this.radarView)}\n`)
  }

  /** As `m2b radar close` does: the entry leaves the lists of the view, or the close is refused. */
  closeOnRadar(id: string): ProcessRunResult {
    let found = false
    for (const topic of this.radarView.topics) {
      for (const kind of ['promise', 'ask', 'wait']) {
        const entries = (topic[kind] ?? []) as { id: string }[]
        found ||= entries.some(entry => entry.id === id)
        topic[kind] = entries.filter(entry => entry.id !== id)
      }
    }
    return found ? ok('') : fail(`no radar entry ${id}`)
  }

  /** As `m2b todos --json` answers: the open tasks by group, no unreadable file and no calendar. */
  todosAnswer(): ProcessRunResult {
    if (this.todosFails !== null) {
      return fail(this.todosFails)
    }
    if (this.todosPrints !== null) {
      return ok(this.todosPrints)
    }
    const events = { configured: false, message: 'no calendar is set up' }
    const answer = `${JSON.stringify({ ...this.todos, unreadable: this.todosUnreadable, events })}\n`
    return this.todosUnreadable.length === 0 ? ok(answer) : { ...ok(answer), exitCode: 1 }
  }

  /** Completes the open task `id` of the owner's list, as the core does; false where the list holds none of that id. */
  completeTodo(id: string | undefined): boolean {
    const groups: TodoGroup[] = ['overdue', 'due_within_7_days', 'later', 'without_date']
    const group = groups.find(name => this.todos[name].some(open => open.id === id))
    if (group === undefined) {
      return false
    }
    this.todos[group] = this.todos[group].filter(open => open.id !== id)
    return true
  }

  /**
   * As `m2b tasks rename` and `m2b tasks due`: changes the open task `id` of the owner's list; a new
   * day puts it under `later`, none under `without_date`. `due` prints the id the task has then:
   * `redatedId` where set, as Apple Reminders gives a new one, else the same.
   */
  changeTodo(verb: 'rename' | 'due', id: string | undefined, value: string): ProcessRunResult {
    if (this.changeFails !== null) {
      return fail(this.changeFails)
    }
    const groups: TodoGroup[] = ['overdue', 'due_within_7_days', 'later', 'without_date']
    const group = groups.find(name => this.todos[name].some(open => open.id === id))
    const task = group === undefined ? undefined : this.todos[group].find(open => open.id === id)
    if (group === undefined || task === undefined) {
      return fail(`no task with id ${id}`)
    }
    if (verb === 'rename') {
      task.title = value
      return ok('')
    }
    const changed = { ...task, id: this.redatedId ?? task.id, due: value === 'none' ? null : value }
    this.todos[group] = this.todos[group].filter(open => open.id !== id)
    this.todos[changed.due === null ? 'without_date' : 'later'].push(changed)
    return ok(`${changed.id}\n`)
  }

  /** The calls that read the owner's open tasks. */
  todosCalls(): string[][] {
    return this.calls.filter(call => call[0] === 'todos')
  }

  /** As `m2b distillate topic --json -- <name>` answers: the topic's lines, or that the distillate holds none of the name. */
  topicAnswer(name: string): ProcessRunResult {
    if (!this.knowsTopics) {
      const stderr = "usage: m2b distillate [-h] {off,on} ...\nm2b distillate: error: argument action: invalid choice: 'topic'\n"
      return { ...fail(''), exitCode: 2, stderr }
    }
    if (this.topicFails !== null) {
      return { ...fail(this.topicFails), exitCode: 3 }
    }
    const held = this.topicLines[name]
    const facts = held?.facts ?? []
    const answer = { name, found: held !== undefined, facts, current: held?.current ?? [] }
    const withFiles = facts.map((statement, at) => ({ statement, file: held?.files?.[at] ?? null }))
    return ok(JSON.stringify(this.namesFactFiles ? { ...answer, facts_with_files: withFiles } : answer))
  }

  /** As `m2b distillate topics --json` answers: what every session starts with, and each topic with its counts. */
  distillateAnswer(): ProcessRunResult {
    if (this.distillateTopicsOlder) {
      const stderr = "usage: m2b distillate [-h] {off,on,topic} ...\nm2b distillate: error: argument action: invalid choice: 'topics'\n"
      return { exitCode: 2, stdout: '', stderr, isStdoutTruncated: false, isStderrTruncated: false }
    }
    if (this.distillateTopicsFails !== null) {
      return fail(this.distillateTopicsFails)
    }
    return ok(this.distillatePrints ?? `${JSON.stringify(this.distillate)}\n`)
  }

  /** The calls that read what every session starts with and the topics. */
  factsCalls(): string[][] {
    return this.calls.filter(call => call[0] === 'distillate' && call[1] === 'topics')
  }

  /** The calls that read a fact file or a note by its name. */
  sourceCalls(): string[][] {
    return this.calls.filter(call => call[0] === 'source')
  }

  /** The calls that read a source a fact rests on, for the pane. */
  viewerCalls(): string[][] {
    return this.calls.filter(readsASource)
  }

  /** The calls that opened a file of the archive in the system's viewer, or tried to. */
  openCalls(): string[][] {
    return this.calls.filter(call => call[0] === 'store' && call[1] === 'open')
  }

  /** The calls that turned the distillate off or on for a folder. */
  folderCalls(): string[][] {
    return this.calls.filter(call => call[0] === 'distillate' && call[1] !== 'topic' && call[1] !== 'topics')
  }

  /** The calls that read a topic's lines. */
  topicCalls(): string[][] {
    return this.calls.filter(call => call[0] === 'distillate' && call[1] === 'topic')
  }

  /** As `m2b band --json --session <id> --session-only` answers: the version and what the session was given. */
  sessionAnswer(args: readonly string[]): ProcessRunResult {
    if (!this.knowsSessions) {
      // As argparse refuses: its usage first, the reason on the line below.
      const stderr = 'usage: m2b [-h] [--version]\nm2b: error: unrecognized arguments: --session-only\n'
      return { ...fail(''), exitCode: 2, stderr }
    }
    if (this.lookFails !== null) {
      return fail(this.lookFails)
    }
    const id = args[args.indexOf('--session') + 1]
    const noted = this.given
    const session = this.sessionPart ?? {
      id,
      known: noted !== null,
      topics: noted?.topics ?? [],
      distillate: {
        at_start: noted?.atStart ?? null,
        off_under: noted?.offUnder ?? null,
        ...(noted?.folder === undefined ? {} : { folder: noted.folder }),
      },
      ...(noted?.cockpit === undefined ? {} : { cockpit: noted.cockpit }),
    }
    return ok(JSON.stringify({ version: this.version, session }))
  }

  /** The tasks due as the tasks part names them: by the key of the core that answers, and by what the band shows. */
  duePart(): Record<string, unknown> {
    if (this.dueTasks === null) {
      return {}
    }
    const due = this.dueTasks.map(task => ({ ...task, notes: '', completed: false, dropped: false, marker: null }))
    if (this.shows === null) {
      return { due }
    }
    return { due_by_today: due, ...(this.shows.dueTasks === 'list' ? { due } : {}) }
  }

  /**
   * As `m2b band --json` answers: the band's settings, the open curator tasks by marker, or the
   * error, and the status; with `--tasks-only` the tasks alone.
   */
  bandAnswer(isTasksOnly = false): ProcessRunResult {
    if (this.statusFails) {
      return fail('could not read the machine config')
    }
    if (this.bandPrints !== null) {
      return ok(this.bandPrints)
    }
    if (this.beforeCandidateList !== null) {
      this.beforeCandidateList()
      this.beforeCandidateList = null
    }
    const open = (marker: string): FakeTask[] => this.tasks.filter(task => task.marker === marker && !task.completed)
    const error = this.isStoreMissing
      ? 'not set up: no store.json in the store /home/alex/Notes. Run /m2b:m2b setup in Claude Code; without Claude Code, m2b setup apply (https://github.com/Kolibee-GmbH/m2b/blob/main/docs/getting-started.md).'
      : this.failure
    const tasks =
      error === null
        ? {
            candidates: open('candidate'),
            questions: open('current'),
            reviews: open('review'),
            ...this.duePart(),
            ...(this.reviewDetails !== null && open('review').length > 0 ? { review: this.reviewDetails } : {}),
          }
        : { error }
    if (isTasksOnly) {
      return ok(JSON.stringify({ tasks }))
    }
    const proposals = this.proposalsPart ?? this.waitingProposals()
    const band = this.bandPart === undefined ? this.settingsPart() : { band: this.bandPart }
    const edits = this.countsEdits ? { edits_not_kept: Object.values(this.edits).filter(edit => edit.differs).length } : {}
    const radar = this.radarCounts === null ? {} : { radar: this.radarCounts }
    return ok(JSON.stringify({ version: this.version, ...band, tasks, ...(proposals === null ? {} : { proposals }), status: this.status, ...edits, ...radar }))
  }

  /** What `m2b source --json --viewer` names under `edit` for `file`: its copy, and the kept edits that wait. */
  editPart(file: string): Record<string, unknown> {
    const edit = this.edits[file]
    return {
      copy: edit === undefined ? null : editCopyPath(file),
      differs: edit?.differs ?? false,
      fact_file_changed: edit?.factFileChanged ?? false,
      kept: this.keptEdits[file] ?? [],
    }
  }

  /** `m2b store edit --json [--keep | --discard] -- <file>`, as the core answers each. */
  editAnswer(args: readonly string[]): ProcessRunResult {
    const file = args.at(-1) ?? ''
    const edit = this.edits[file]
    if (args.includes('--keep')) {
      if (this.keepRefusal !== null) {
        return this.keepRefusal
      }
      if (edit === undefined) {
        return fail(`there is no editing copy of ${file}; m2b store edit ${file} makes one`)
      }
      delete this.edits[file]
      if (!edit.differs) {
        return ok(JSON.stringify({ kept: null }))
      }
      const capture = '20261125T101500Z-cli-ef56.md'
      this.keptEdits[file] = [...(this.keptEdits[file] ?? []), capture]
      return ok(JSON.stringify({ kept: `inbox/${capture}` }))
    }
    if (args.includes('--discard')) {
      delete this.edits[file]
      return ok(JSON.stringify({ discarded: edit !== undefined }))
    }
    if (this.editRefusal !== null) {
      return this.editRefusal
    }
    this.edits[file] ??= { differs: false, factFileChanged: false }
    return ok(JSON.stringify({ copy: editCopyPath(file), opened: this.editNotOpened === null, not_opened: this.editNotOpened }))
  }

  /** The calls of `m2b store edit`, in the order they ran. */
  editCalls(): string[][] {
    return this.calls.filter(call => call[0] === 'store' && call[1] === 'edit')
  }

  /** The `band` part as the installed core names the machine's settings; none from a core before them. */
  settingsPart(): Record<string, unknown> {
    if (this.shows === null) {
      return {}
    }
    const place = this.knowsPlace ? { place: this.shows.place } : {}
    return { band: { ...place, due_tasks: this.shows.dueTasks, topics: this.shows.topics } }
  }

  waitingProposals(): unknown {
    if (this.proposalsError !== null) {
      return { error: this.proposalsError }
    }
    if (this.proposals === null) {
      return null
    }
    const waiting = this.proposals.filter(proposed => proposed.answer === undefined)
    return {
      proposals: waiting.map(({ answer: _, ...fields }) => fields),
      answered: this.proposals.length - waiting.length,
      ...(this.handedInWaiting === null ? {} : { handed_in: this.handedInWaiting }),
    }
  }

  /** As the core answers a start after the answers, from the proposals this fake holds. */
  afterAnswers(): ProcessRunResult {
    if (this.afterAnswersAnswer !== null) {
      return this.afterAnswersAnswer
    }
    const proposed = this.proposals ?? []
    if (proposed.some(one => one.answer === undefined)) {
      return runStart('proposals-wait', '1 proposal still waits for an answer')
    }
    return proposed.some(one => one.answer === 'keep')
      ? runStart('started', RUN_STARTED)
      : runStart('nothing-kept', 'no kept proposal waits for a curation run')
  }

  /** The calls that started a curation run, or tried to. */
  curateCalls(): string[][] {
    return this.calls.filter(call => call[0] === 'curate')
  }

  /** The calls that listed the settings or changed one. */
  settingCalls(): string[][] {
    return this.calls.filter(call => call[0] === 'settings')
  }

  /** The calls that answered proposals. */
  answers(): string[][] {
    return this.calls.filter(call => call[0] === 'proposals' && call[1] !== 'add')
  }

  writes(): string[][] {
    return this.calls.filter(call => call[0] === 'tasks')
  }
}

const NOT_SET_UP = 'not set up: no machine config at /home/alex/.config/m2b/config.json'

/**
 * Whether a call reads a note or a document a fact rests on, for the pane: `m2b source --json
 * --viewer` with a name of the archive, which begins with its moment (`20261012T081500Z-`). The
 * pane reads a fact file with `--viewer` too, by a name that has no moment.
 */
export function readsASource(args: readonly string[]): boolean {
  return args[0] === 'source' && args.includes('--viewer') && /^\d{8}T\d{6}Z-/.test(args.at(-1) ?? '')
}

/** Where the core keeps the editing copy of `file` on the test's machine. */
export function editCopyPath(file: string): string {
  return `/home/alex/.local/state/m2b/edits/${file}`
}

export function ok(stdout: string): ProcessRunResult {
  return { exitCode: 0, stdout, stderr: '', isStdoutTruncated: false, isStderrTruncated: false }
}

export function fail(message: string): ProcessRunResult {
  return { exitCode: 1, stdout: '', stderr: `m2b: ${message}\n`, isStdoutTruncated: false, isStderrTruncated: false }
}

/** A group of the settings as `m2b settings --json` names it: `folded` marks the one a view keeps behind one row. */
export type FakeGroup = { name: string; title: string; folded: boolean }

/** The core's four groups, in its order: three of choices, and what only informs or is changed by a command. */
export const SETTING_GROUPS: readonly FakeGroup[] = [
  { name: 'shows', title: 'What m2b shows', folded: false },
  { name: 'reads', title: 'What m2b reads', folded: false },
  { name: 'curation', title: 'Curation', folded: false },
  { name: 'about', title: 'About this setup', folded: true },
]

/** A setting as `m2b settings --json` lists it: `group` is the name of its group, `place` its place there, counted from one. */
export type FakeSetting = {
  key: string
  file: string
  scope: string
  group: string
  place: number
  kind: string
  title: string
  does: string
  read: boolean
  value: unknown
  shows: string | null
  default: unknown
  choices: unknown[]
  changed_by: string
  change: string | null
  curation: boolean
}

/** A setting of this machine that shows a value a command changes, at `place` of `group`, with whatever `fields` say otherwise. */
export function fakeSetting(key: string, title: string, group: string, place: number, fields: Partial<FakeSetting> = {}): FakeSetting {
  return {
    key,
    file: 'config.json',
    scope: 'machine',
    group,
    place,
    kind: 'shown',
    title,
    does: `What ${key} does.`,
    read: true,
    value: null,
    shows: 'not set',
    default: null,
    choices: [],
    changed_by: 'command',
    change: `m2b config set ${key} <value>`,
    curation: false,
    ...fields,
  }
}

/** The fields of a switch of on and off. */
export function onOff(key: string, isOn: boolean): Partial<FakeSetting> {
  return {
    kind: 'switch',
    value: isOn,
    shows: isOn ? 'on' : 'off',
    default: false,
    choices: [true, false],
    change: `m2b settings set ${key} true|false`,
  }
}

/** The fields of a switch of a few names, with the one that is set. */
export function oneOf(key: string, choices: string[], value: string): Partial<FakeSetting> {
  return { kind: 'switch', value, shows: value, default: value, choices, change: `m2b settings set ${key} ${choices.join('|')}` }
}

/** The fields that put a setting into the store's file, and into the owner's. */
export const IN_STORE: Partial<FakeSetting> = { file: 'store.json', scope: 'store' }
export const OF_OWNER: Partial<FakeSetting> = { file: 'profile.json', scope: 'owner' }

export const NOTES = '/home/alex/Notes'

/** Where each setting of `settingsCatalog` stands in the list, which is by file: the place a press names. */
export const SETTING_AT = {
  MACHINE_ID: 0,
  PATH: 1,
  DUE: 2,
  MODEL: 3,
  PAUSED: 4,
  PROPOSE: 5,
  SKIP: 6,
  EXECUTABLES: 7,
  CURATING: 8,
  BACKEND: 9,
  TIMEOUT: 10,
  LANGUAGE: 11,
  CUSTOMERS: 12,
} as const

/**
 * Thirteen settings as `m2b settings --json` lists them, by file: each kind, each file and each
 * way a setting changes, in every group. The order in a group is not the order of the list: the
 * curating machine, of the store's file, stands between two settings of this machine, and the
 * store folder before this machine's name.
 */
export function settingsCatalog(): FakeSetting[] {
  return [
    fakeSetting('machine_id', "This machine's name", 'about', 2, { value: 'tower-1', shows: 'tower-1', changed_by: 'never by hand', change: null }),
    fakeSetting('store.path', 'Store folder', 'about', 1, { value: NOTES, shows: NOTES, change: 'm2b config set store.path <folder>' }),
    fakeSetting('band.due_tasks', 'Tasks in the band', 'shows', 1, oneOf('band.due_tasks', ['off', 'count', 'list'], 'count')),
    fakeSetting('curation.model', 'Model of curation', 'curation', 1, { ...oneOf('curation.model', ['haiku', 'sonnet'], 'haiku'), curation: true }),
    fakeSetting('curation.paused', 'Curation paused', 'curation', 3, { ...onOff('curation.paused', false), curation: true }),
    fakeSetting('sessions.propose', 'Sessions hand in proposals', 'reads', 1, onOff('sessions.propose', false)),
    fakeSetting('distillate.skip_under', 'Folders m2b is left out of', 'reads', 2, {
      kind: 'named',
      shows: '2 folders',
      change: 'm2b distillate off|on [<folder>]',
    }),
    fakeSetting('executables', 'Programs m2b starts', 'about', 5, { kind: 'named', shows: '3 named', change: 'm2b config set executables.<program> <path>' }),
    fakeSetting('curating_machine', 'Curating machine', 'curation', 2, { ...IN_STORE, value: 'tower-1', shows: 'tower-1', change: 'm2b curate take-over' }),
    fakeSetting('tasks.backend', 'Task list', 'about', 3, { ...IN_STORE, value: 'markdown', shows: 'markdown', changed_by: 'setup', change: '/m2b:setup' }),
    fakeSetting('tasks.timeout_seconds', 'Time limit of a tasks call', 'about', 4, {
      ...IN_STORE,
      value: 20,
      shows: '20',
      default: 20,
      changed_by: 'by hand',
      change: 'edit tasks.timeout_seconds in store.json, in the store folder',
    }),
    fakeSetting('language', 'Language', 'curation', 4, { ...OF_OWNER, ...oneOf('language', ['de', 'en'], 'en') }),
    fakeSetting('customers', 'Customers', 'about', 6, { ...OF_OWNER, kind: 'named', shows: '2 customers', changed_by: 'setup', change: '/m2b:worklog-setup' }),
  ]
}

/** What the core says to a session that turns handing in on, in short. */
export const NO_SESSION_TURNS_IT_ON = 'sessions.propose is turned on in a terminal of your own, outside Claude Code'

/** The core's two commands for the settings, `m2b settings --json` and `m2b settings set`, answered from memory. */
export class FakeSettings {
  entries: FakeSetting[]
  /** The groups the answer names; null as a core from before it sorted the settings answers, without the key. */
  groups: FakeGroup[] | null = SETTING_GROUPS.map(group => ({ ...group }))
  curates: boolean | null = true
  notRead: Record<string, string> = {}
  /** When set, `m2b settings set` refuses with this line and changes nothing. */
  refuses: string | null = null
  /** When set, `m2b settings` fails with this as its message. */
  listFails: string | null = null
  /** When set, `m2b settings --json` answers this instead, whatever its shape. */
  part: unknown = undefined
  /** The variables each `m2b settings set` was handed, one entry per call. */
  readonly changedWith: (Record<string, string> | undefined)[] = []

  constructor(entries: FakeSetting[] = settingsCatalog()) {
    this.entries = entries
  }

  /** The answer of `m2b settings --json` as it is now. */
  answer(): unknown {
    const groups = this.groups === null ? {} : { groups: this.groups }
    return this.part ?? { curates: this.curates, not_read: this.notRead, ...groups, settings: this.entries }
  }

  handle = (args: readonly string[], env?: Record<string, string>): ProcessRunResult => {
    if (args[0] !== 'set') {
      return this.listFails === null ? ok(JSON.stringify(this.answer())) : fail(this.listFails)
    }
    this.changedWith.push(env)
    const [key, value] = args[1] === '--' ? args.slice(2) : args.slice(1)
    // As the core: no call that carries a `CLAUDECODE` with a value turns handing in on.
    if (key === 'sessions.propose' && value === 'true' && env?.['CLAUDECODE']) {
      return { ...fail(NO_SESSION_TURNS_IT_ON), exitCode: 2 }
    }
    const found = this.entries.find(one => one.key === key && one.kind === 'switch')
    if (this.refuses !== null || found === undefined) {
      return { ...fail(this.refuses ?? `${key} is no switch`), exitCode: 2 }
    }
    found.value = value === 'true' ? true : value === 'false' ? false : value
    found.shows = found.value === true ? 'on' : found.value === false ? 'off' : String(found.value)
    return ok('')
  }
}

/** A fake launcher whose core knows the settings, with those settings to set a test up. */
export function settingsWorld(entries: FakeSetting[] = settingsCatalog()): { fake: FakeM2b; settings: FakeSettings } {
  const [fake, settings] = [new FakeM2b(), new FakeSettings(entries)]
  fake.onSettings = settings.handle
  return { fake, settings }
}

/** A slash command the mod registered, as `$.command.register` was handed it. */
export type Registered = { name: string; immediate?: true }

/** A tool the mod registered for the model, as `$.tool.register` was handed it. */
export type RegisteredTool = { name: string; description: string; inputSchema: Record<string, unknown>; isDeferred?: boolean }

/** A pane the mod asked to open, with the manners it asked for. */
export type Opened = { id: string; title?: string; focus?: true; closeOnEscape?: true }

export type World = {
  toasts: string[]
  /** Each text the mod put in the prompt box, in the order it did, with where in the box. */
  fills: string[]
  fillModes: (string | undefined)[]
  clock: MockClock
  statuses: (string | undefined)[]
  commands: Registered[]
  tools: RegisteredTool[]
  opened: Opened[]
  /** The ids of the panes that are open now: opened, and not closed since. */
  openPanes: Set<string>
}

/** The pane as Claude Code hands it to the render hook, at a width and in a seat the test chooses. */
export function pane(id: string, bodyColumns = 80, placement: 'dock' | 'inline' | 'widget' = 'dock') {
  return {
    plugin: 'm2b',
    component: 'Pane',
    requestId: id,
    props: {
      title: id,
      isFocused: false,
      bodyColumns,
      placement,
      scroll: { offset: 0, bodyRows: 40 },
      view: {},
    },
  } as const
}

/** Files under the home folder, shared by the sessions of one test: what `$.fs` reads and writes. */
export type Files = Map<string, string>

export async function start(
  $: Engine,
  on: On,
  fake: FakeM2b,
  env: Record<string, string> = {},
  files?: Files,
): Promise<World> {
  const clock = mock.clock(on, { now: NOW })
  mock.env(on, { HOME, ...env })
  on('store.get', (_, e) => ({ value: fake.stored[e.key] }))
  on('store.set', (_, e) => {
    fake.stored[e.key] = e.value
    return { value: undefined }
  })
  on('store.delete', (_, e) => {
    delete fake.stored[e.key]
    return { value: undefined }
  })
  on('fs.exists', (_, e) => {
    if (fake.existsFails) {
      return { deny: `ETIMEDOUT: ${e.path}` }
    }
    return { value: (e.path === fake.launcher && fake.hasLauncher) || (e.path === fake.machineConfig && fake.isSetUp) }
  })
  // An editing copy as the system sees it: its time of the last save, which a test sets as an editor's save would.
  on('fs.stat', (_, e) => {
    fake.stats.push(e.path)
    if (fake.statRefused) {
      return { deny: `EPERM: ${e.path}` }
    }
    const file = Object.keys(fake.edits).find(name => editCopyPath(name) === e.path)
    if (file === undefined) {
      return { deny: `ENOENT: ${e.path}` }
    }
    return { value: { kind: 'file' as const, size: 120, mtimeMs: fake.edits[file]?.savedAtMs ?? 0, isLink: false } }
  })
  on('fs.read', (_, e) => {
    if (e.path.endsWith('/.claude-plugin/plugin.json') && fake.bandVersion !== null) {
      return { value: JSON.stringify({ name: 'm2b', version: fake.bandVersion }) }
    }
    if (e.path === fake.machineConfig && fake.machineConfigText !== null) {
      return { value: fake.machineConfigText }
    }
    const text = files?.get(e.path)
    if (text === undefined) {
      throw new Error(`ENOENT: ${e.path}`)
    }
    return { value: text }
  })
  if (files !== undefined) {
    on('fs.write', (_, e) => {
      files.set(e.path, e.text)
      return { value: undefined }
    })
  }
  const statuses: (string | undefined)[] = []
  const commands: Registered[] = []
  const opened: Opened[] = []
  const openPanes = new Set<string>()
  // Reached only by a close no hook of the mod answered for: the pane is gone then.
  on('ui.close', (_, e) => {
    if (!fake.isCloseHeld) {
      openPanes.delete(e.id)
    }
    return { value: undefined }
  })
  on('ui.panes', () => {
    if (fake.panesFail !== null) {
      return { deny: fake.panesFail }
    }
    return {
      value: [...openPanes].map(id => ({
        id,
        title: id,
        isShown: !fake.isPaneBehind,
        isFocused: false,
        isPlaced: fake.paneWaits === null,
      })),
    }
  })
  const toasts: string[] = []
  const fills: string[] = []
  const fillModes: (string | undefined)[] = []
  on('prompt.read', () => ({ value: { text: fake.promptTyped, cursor: fake.promptTyped.length } }))
  on('prompt.fill', (_, e) => {
    if (fake.fillTakesNothing) {
      return { isFilled: false }
    }
    fills.push(e.text)
    fillModes.push(e.mode)
    return { isFilled: true }
  })
  on('ui.toast', (_, e) => {
    if (fake.toastFails) {
      return { deny: 'the session is closing' }
    }
    toasts.push(e.text)
    return { value: undefined }
  })
  on('ui.open', (_, e) => {
    if (fake.openFails !== null) {
      return { deny: fake.openFails }
    }
    opened.push(e)
    openPanes.add(e.id)
    return fake.paneWaits === null
      ? { value: { isPlaced: true } }
      : { value: { isPlaced: false, reason: fake.paneWaits } }
  })
  on('command.register', (_, e) => {
    commands.push(e)
    return { value: { command: e.name } }
  })
  on('command.list', () => ({ value: fake.listedCommands }))
  const tools: RegisteredTool[] = []
  on('tool.register', (_, e) => {
    tools.push(e)
    return { value: { tool: `mcp__m2b__${e.name}` } }
  })
  // Stands for Claude Code's own permission decision, which the kit does not have.
  on('tool.check', (_, e) => {
    if (e.tool !== 'Bash') {
      return fake.coreVerdict
    }
    fake.shellQuestions.push(String((e.input as { command?: unknown }).command))
    return fake.shellVerdict
  })
  on('process.run', async (_, e) => {
    if (fake.runFails !== null) {
      return { deny: fake.runFails }
    }
    const value = fake.handle(e.argv, e.init?.stdin, e.init?.cwd, e.init?.env)
    const delay = fake.delayMs(e.argv.slice(1))
    if (delay > 0) {
      await clock.sleep(delay)
    }
    return { value }
  })
  on('ui.status', (_, e) => {
    statuses.push(e.text)
    return { value: undefined }
  })
  on('session.start', (_, e) => ({ cwd: e.cwd }))
  on('session.id', () => (fake.sessionId === null ? { deny: 'the session has no id yet' } : { value: fake.sessionId }))
  on('session.root', () => (fake.root === null ? { deny: 'the session has no root' } : { value: fake.root }))
  on('turn.complete', (_, e) => ({ text: e.answer }))
  on('session.end', (_, e) => ({ sessionId: e.sessionId }))
  // A compaction asked to `skip` is one a hook blocked: the conversation stays as it is.
  on('session.compact', (_, e) => (e.instructions === 'skip' ? { skip: 'a hook blocked it' } : { messages: e.messages }))
  // Stands for the engine's own drawing, which is what the band leaves to when it has nothing to show.
  // The hint line is drawn as the terminal draws it: the engine's text, and at its end what a hook added.
  on('ui.render', ($, e) => {
    const { Box, Text } = $.ui.resolve(e)
    if (e.component !== 'PromptHint') {
      return <Text>{ENGINES_OWN_DRAWING}</Text>
    }
    // Each in a box of its own: the kit hands a box on with its key, a text without.
    return (
      <Box flexDirection="row">
        <Box key={ENGINES_HINT}>
          <Text>{e.props.hint}</Text>
        </Box>
        {e.props.tail !== undefined && (
          <Box key={ENGINES_TAIL}>
            <Text>{e.props.tail}</Text>
          </Box>
        )}
      </Box>
    )
  })
  await $.session.start({ cwd: '/', surface: 'terminal', isInteractive: true })
  await clock.advance(1)
  return { clock, statuses, commands, tools, opened, toasts, fills, fillModes, openPanes }
}

/** An element inside a drawing: its tag, its props and what it holds. */
type Element = { type: string; props: Record<string, unknown>; children?: unknown[] }

/** An element as the kit hands it on: one drawn without a prop, as a text to be read plainly is, comes without `props`. */
type HandedOn = Omit<Element, 'props'> & { props?: Record<string, unknown> }

/** An element a drawing was asked for: its tag, its key, its props, the text it shows and what it holds. */
type Found = { type: string; key: string | undefined; props: Record<string, unknown>; text: string; children: unknown[] }

/** A drawing of the band or of the pane, as far as these helpers read it. */
type Drawn = {
  find: (q: { key: string }) => Promise<Found | undefined>
  findAll: (q: { type?: string; text?: string }) => Promise<Found[]>
}

function isElement(value: unknown): value is HandedOn {
  return typeof value === 'object' && value !== null && 'type' in value
}

function elementsIn(children: unknown[] | undefined, type?: string): Element[] {
  return (children ?? [])
    .filter(isElement)
    .filter(child => type === undefined || child.type === type)
    .map(child => ({ ...child, props: child.props ?? {} }))
}

/**
 * The text an element shows: its own strings and those of the texts inside it, in the order drawn.
 * A link shows its words alone, as a terminal that draws links does, not its address.
 */
export function shownText(element: HandedOn): string {
  return (element.children ?? []).map(child => (isElement(child) ? shownText(child) : String(child))).join('')
}

/** The key of the band's row, of the tasks listed below it, and of its one button. */
export const BAND_ROW = 'row:m2b'
const BAND_TASKS = 'tasks'
export const OPEN = 'open'
/** The key of the hint line where m2b draws it, with the band at its end. */
export const HINT_ROW = 'row:m2b-below'

const ENGINES_HINT = 'engine:hint'
const ENGINES_TAIL = 'engine:tail'

/** The hint line as the engine drew it: its text, and what was added at its end, null where nothing was. */
export type EnginesHint = { hint: string; tail: string | null }

/** The hint line the engine's stand-in drew; null where m2b drew the line itself. */
export async function enginesHint(ui: Drawn): Promise<EnginesHint | null> {
  const hint = await ui.find({ key: ENGINES_HINT })
  return hint === undefined ? null : { hint: hint.text, tail: (await ui.find({ key: ENGINES_TAIL }))?.text ?? null }
}

/** The line of the band's row: the one text that is cut where the row is too narrow, with its pieces inside. */
async function bandLineOf(ui: Drawn): Promise<{ isNamed: boolean; line: Element | undefined } | null> {
  const row = await ui.find({ key: BAND_ROW })
  if (row === undefined) {
    return null
  }
  const line = elementsIn(row.children, 'Text').find(text => text.props['wrap'] === 'truncate-end')
  // The name stands in a box of its own, which keeps it whole where the row is too narrow.
  return { isNamed: elementsIn(row.children, 'Box').some(box => shownText(box) === 'm2b'), line }
}

/**
 * The band as m2b drew it. `isNamed`: `m2b` stands before the row in a box of its own, which
 * keeps it whole. `says`:
 * the row's pieces as the one line they are drawn in. `below`: the lines under the row, a task as
 * its word and its title. `buttons`: the keys of every button of the band.
 */
export type ShownBand = { isNamed: boolean; says: string; below: string[]; buttons: (string | undefined)[] }

/** The band's row and what stands below it; null where m2b drew no band. */
export async function shownBand(ui: Drawn): Promise<ShownBand | null> {
  const row = await bandLineOf(ui)
  if (row === null) {
    return null
  }
  const below = elementsIn((await ui.find({ key: BAND_TASKS }))?.children)
  return {
    isNamed: row.isNamed,
    says: row.line === undefined ? '' : shownText(row.line),
    below: below.map(under =>
      under.type === 'Box'
        ? elementsIn(under.children, 'Text')
            .map(text => shownText(text).trim())
            .join(' ')
        : shownText(under),
    ),
    buttons: (await ui.findAll({ type: 'Button' })).map(button => button.key),
  }
}

/** A band of one row: what it says after `m2b`, and `open`. */
export function rowSaying(says: string): ShownBand {
  return { isNamed: true, says, below: [], buttons: [OPEN] }
}

/** The calm band, with nothing to say: `m2b` and `open`, no word between them and nothing below. */
export const CALM_ROW: ShownBand = { isNamed: true, says: '', below: [], buttons: [OPEN] }

/** A band whose row is a sentence that names m2b itself, so no `m2b` stands before it. */
export function sentenceOfM2b(says: string): ShownBand {
  return { isNamed: false, says, below: [], buttons: [OPEN] }
}

/** How far the box of m2b's name may shrink where the band's row is too narrow, and how the row's counts are cut. */
export async function widthsOfTheRow(ui: Drawn): Promise<{ nameShrinks: unknown; countsWrap: unknown } | null> {
  const row = await ui.find({ key: BAND_ROW })
  const name = elementsIn(row?.children, 'Box').find(box => shownText(box) === 'm2b')
  const line = (await bandLineOf(ui))?.line
  return name === undefined || line === undefined ? null : { nameShrinks: name.props['flexShrink'], countsWrap: line.props['wrap'] }
}

/** A piece of text in the band with the props it is drawn by. */
export type BandPiece = { text: string; color: unknown; dimColor: unknown }

function pieceOf(text: Element): BandPiece {
  return { text: shownText(text), color: text.props['color'], dimColor: text.props['dimColor'] }
}

/** The pieces of the band's row in the order drawn, each with its color and whether it is dimmed. */
export async function bandPieces(ui: Drawn): Promise<BandPiece[]> {
  return elementsIn((await bandLineOf(ui))?.line?.children, 'Text').map(pieceOf)
}

/** The two texts of a task listed below the band's row: when it is due, as wide as drawn, and its title. */
export async function listedTask(ui: Drawn, id: string): Promise<{ due: BandPiece; title: BandPiece & { wrap: unknown } } | null> {
  const [due, title] = elementsIn((await ui.find({ key: `task:${id}` }))?.children, 'Text')
  return due === undefined || title === undefined ? null : { due: pieceOf(due), title: { ...pieceOf(title), wrap: title.props['wrap'] } }
}

/** The view the pane starts in, drawn beside the chat: every row that is answered stands there with its buttons. */
export function startView($: Engine, surface: 'terminal' | 'desktop' = 'terminal') {
  return $.ui.mount({ ...pane('m2b'), surface })
}

const ANSWERS = /^(keep|drop|undo|ok):/

/** The keys of the buttons that answer a row: keep, drop, ok and undo, without those that turn the pane. */
export async function answerKeys(ui: { findAll: (q: { type: string }) => Promise<{ key?: string | undefined }[]> }): Promise<string[]> {
  return (await ui.findAll({ type: 'Button' })).map(button => button.key ?? '').filter(key => ANSWERS.test(key))
}

/** The key of the box that holds the pane's row of tabs. */
const TABS = 'tabs'
const TAB_IDS: readonly TabId[] = ['cockpit', 'overview', 'proposals', 'review', 'tasks', 'facts', 'settings']

/**
 * A tab of the pane's row as drawn: its label, and the key of its button; `key` is null for the
 * tab whose view is shown, which is a text and no button.
 */
export type ShownTab = { label: string; key: string | null }

/** The pane's row of tabs in the order drawn; empty where the pane draws none. */
export async function shownTabs(ui: Drawn): Promise<ShownTab[]> {
  return elementsIn((await ui.find({ key: TABS }))?.children).map(tab => {
    if (tab.type === 'Button') {
      return { label: String(tab.props['label']), key: String(tab.props['key']) }
    }
    if (tab.type !== 'Text') {
      throw new Error(`the row of tabs holds a ${tab.type}`)
    }
    return { label: shownText(tab), key: null }
  })
}

/** Which tab the row marks as the one shown: one of the six by its place, or the seventh beside them. */
export async function shownTab(ui: Drawn): Promise<Shown> {
  // One of the seven is shown as a button in the accent, a tab beside them as text.
  const at = elementsIn((await ui.find({ key: TABS }))?.children).findIndex(tab => tab.type === 'Text' || tab.props['variant'] === 'primary')
  if (at === -1) {
    throw new Error('the pane marks no tab as the one shown')
  }
  return TAB_IDS[at] ?? 'aside'
}

/** The label of the tab the row marks as the one shown. */
export async function shownLabel(ui: Drawn): Promise<string | undefined> {
  const shown = await shownTab(ui)
  const row = await shownTabs(ui)
  return shown === 'aside' ? row.find(tab => tab.key === null)?.label : row[TAB_IDS.indexOf(shown)]?.label
}

/** Presses the tab that turns the pane to `to`, under the key it has above the view drawn now. */
export async function pressTab(ui: Drawn & { press: (target: { key: string }) => Promise<unknown> }, to: TabId): Promise<void> {
  await ui.press({ key: tabKey(to, await shownTab(ui)) })
}

/**
 * What the pane's view draws of the given tags, in the order drawn: everything but the row of
 * tabs above it. The row is the first thing the pane draws, which is checked here.
 */
export async function inView(ui: Drawn, ...types: string[]): Promise<Found[]> {
  const drawn = (await ui.findAll({})).filter(found => types.includes(found.type))
  const inRow = elementsIn((await ui.find({ key: TABS }))?.children).filter(tab => types.includes(tab.type))
  expect(drawn.slice(0, inRow.length).map(found => found.key ?? found.text)).toEqual(
    inRow.map(tab => (tab.type === 'Button' ? String(tab.props['key']) : shownText(tab))),
  )
  // The overview's field `note` is drawn next, above its parts; `noteLines` reads it.
  const field = await ui.find({ key: NOTE_BOX })
  const inField = field === undefined ? 0 : types.reduce((sum, type) => sum + allIn(asElement(field), type).length, 0)
  return drawn.slice(inRow.length + inField)
}

/** The key of the box that holds the overview's field `note`, its day and what it says. */
export const NOTE_BOX = 'note'

/** What the overview's field `note` draws, as `linesOf` reads it; null where the view has none. */
export function noteLines(ui: Drawn): Promise<string[] | null> {
  return linesAt(ui, NOTE_BOX)
}

function asElement(found: Found): Element {
  return { ...found, props: found.props ?? {} } as Element
}

/** The keys of the buttons of the pane's view, without the tabs above it. */
export async function viewButtons(ui: Drawn): Promise<string[]> {
  return (await inView(ui, 'Button')).map(button => button.key ?? '')
}

/**
 * The texts m2b drew, without the engine's own drawing and without the pane's row of tabs, which
 * `shownTabs` reads. Whether the engine draws beside a band that shows something depends on the
 * Claude Code version: up to 2.1.322 the band stands in its place, from 2.1.323 the engine draws
 * below it.
 */
export async function texts(ui: Drawn): Promise<string[]> {
  return (await inView(ui, 'Text')).map(found => found.text.trim()).filter(text => text !== '' && text !== ENGINES_OWN_DRAWING)
}

/** Every text on the surface, the engine's own drawing included: `[ENGINES_OWN_DRAWING]` when m2b drew nothing. */
export async function everyText(ui: Drawn): Promise<string[]> {
  return (await ui.findAll({ type: 'Text' })).map(found => found.text.trim()).filter(text => text !== '')
}

/**
 * What an element draws, as the lines it stands on: a text is a line, a button its label in
 * brackets, a row its pieces side by side, a column the lines of what it holds. A text padded to a
 * column of its own is read without the padding.
 */
function linesOf(element: Element): string[] {
  if (element.type === 'Text') {
    return [shownText(element).trim()]
  }
  if (element.type === 'Input') {
    // A field as `label: text`, with its placeholder in parentheses while it holds nothing.
    const value = String(element.props['value'] ?? '')
    const shown = value === '' ? `(${String(element.props['placeholder'] ?? '')})` : value
    return [element.props['label'] === undefined ? shown : `${String(element.props['label'])}: ${shown}`]
  }
  if (element.type === 'Button') {
    // A plain Button is drawn as its label alone, the row it stands for.
    const label = String(element.props['label'])
    return [element.props['plain'] === true ? label : `[${label}]`]
  }
  const inside = elementsIn(element.children).flatMap(linesOf)
  if (element.props['flexDirection'] !== 'row') {
    return inside
  }
  return [inside.join(Number(element.props['columnGap'] ?? 0) > 0 ? ' ' : '')]
}

/** Every element of a tag under an element, itself included, in the order drawn. */
function allIn(element: Element, type: string): Element[] {
  const inside = elementsIn(element.children).flatMap(child => allIn(child, type))
  return element.type === type ? [element, ...inside] : inside
}

/** The lines of the element drawn under `key`, read as `linesOf` reads them; null where the drawing holds none. */
export async function linesAt(ui: Drawn, key: string): Promise<string[] | null> {
  const found = await ui.find({ key })
  return found === undefined ? null : linesOf(found)
}

/** The title of each part of the overview, by the key the part is drawn under. */
export const PARTS = { waits: 'm2b asks you', today: 'Today', session: 'This session', m2b: 'm2b' } as const
/** The line the overview draws in place of "m2b asks you" and "Today" where neither has a row. */
export const NOTHING_AT_ALL = 'Nothing waits for you, nothing due today.'

/** Whether the lines drawn begin as the overview does: with what waits, or with the quiet line in its place. */
export function isTheOverview(lines: readonly string[]): boolean {
  return lines.includes(PARTS.waits) || lines.includes(NOTHING_AT_ALL)
}
/**
 * The key a part is drawn under, in whichever view: the overview's four, the one part of the
 * proposals, of a search and of a topic, the review's `run` beside its own `waits`, the
 * settings' four, named like the core's groups, the two of the facts, the two of a fact's file and
 * the three of a source a fact rests on.
 */
export type PartKey =
  | keyof typeof PARTS
  | 'lessons'
  | 'proposals'
  | 'run'
  | 'search'
  | 'topic'
  | 'shows'
  | 'reads'
  | 'curation'
  | 'about'
  | 'facts:start'
  | 'facts:topics'
  | 'fact'
  | 'fact:evidence'
  | 'source'
  | 'source:outline'
  | 'source:added'

const PART_KEY = /^part:/

/**
 * A part of a view as drawn: its key without `part:`, its title, the count at the end of the
 * title's line, null where there is none, and the lines below.
 */
export type ShownPart = { key: string; title: string; count: string | null; lines: string[] }

function shownPart(part: Found): ShownPart {
  const [heading, ...body] = elementsIn(part.children)
  const [title, count] = elementsIn(heading?.children, 'Text')
  return {
    key: (part.key ?? '').replace(PART_KEY, ''),
    title: title === undefined ? '' : shownText(title),
    count: count === undefined ? null : shownText(count),
    lines: body.flatMap(linesOf),
  }
}

/** The parts of the view the pane shows, in the order drawn; empty where it draws none. */
export async function shownParts(ui: Drawn): Promise<ShownPart[]> {
  return (await ui.findAll({ type: 'Box' })).filter(box => PART_KEY.test(box.key ?? '')).map(shownPart)
}

/** The lines of one part of the view shown, below its title; null where the part is left out. */
export async function partLines(ui: Drawn, key: PartKey): Promise<string[] | null> {
  const part = await ui.find({ key: `part:${key}` })
  return part === undefined ? null : shownPart(part).lines
}

/**
 * How a part is framed and headed: the style, color and padding of its frame, the color and weight
 * of its title, and the color of its count, undefined where it has none.
 */
export type PartLook = {
  borderStyle: unknown
  borderColor: unknown
  paddingX: unknown
  titleColor: unknown
  titleWeight: unknown
  countColor: unknown
}

export async function partLook(ui: Drawn, key: PartKey): Promise<PartLook | null> {
  const part = await ui.find({ key: `part:${key}` })
  if (part === undefined) {
    return null
  }
  const [heading] = elementsIn(part.children)
  const [title, count] = elementsIn(heading?.children, 'Text')
  return {
    borderStyle: part.props['borderStyle'],
    borderColor: part.props['borderColor'],
    paddingX: part.props['paddingX'],
    titleColor: title?.props['color'],
    titleWeight: title?.props['weight'],
    countColor: count?.props['color'],
  }
}

/** How a text is drawn: its color, whether it is dimmed, and how it wraps. */
export type TextLook = { color: unknown; dimColor: unknown; wrap: unknown }

/** How the text that reads exactly `text` is drawn, the first where several do; null where none does. */
export async function lookOf(ui: Drawn, text: string): Promise<TextLook | null> {
  const found = (await ui.findAll({ type: 'Text', text })).find(one => one.text.trim() === text)
  return found === undefined ? null : { color: found.props['color'], dimColor: found.props['dimColor'], wrap: found.props['wrap'] }
}

/** A button as drawn: its key, its label, and what marks it as the one accent of its row or as one beside the point. */
export type ShownButton = { key: string; label: string; variant: unknown; dimColor: unknown }

/** The buttons of the element drawn under `key`, in the order drawn; empty where the drawing holds none. */
export async function buttonsAt(ui: Drawn, key: string): Promise<ShownButton[]> {
  const found = await ui.find({ key })
  return (found === undefined ? [] : allIn(found, 'Button')).map(button => ({
    key: String(button.props['key']),
    label: String(button.props['label']),
    variant: button.props['variant'],
    dimColor: button.props['dimColor'],
  }))
}

/**
 * The pieces of the path drawn inside the element under `key`, in the order drawn: the path is a
 * row that breaks between its pieces and nowhere else.
 */
export async function pathPieces(ui: Drawn, key: string): Promise<string[]> {
  const found = await ui.find({ key })
  const path = found === undefined ? undefined : allIn(found, 'Box').find(box => box.props['flexWrap'] === 'wrap')
  return elementsIn(path?.children, 'Text').map(shownText)
}

/** A piece of text as drawn: what it says, and every prop that sets how it reads. */
export type ShownPiece = { text: string; color: unknown; dimColor: unknown; weight: unknown; strikethrough: unknown }

/**
 * The innermost texts of the element drawn under `key`, in the order drawn: a line drawn in
 * pieces, as a changed fact is, comes as its pieces and not as the line that holds them.
 */
export async function piecesAt(ui: Drawn, key: string): Promise<ShownPiece[]> {
  const found = await ui.find({ key })
  return (found === undefined ? [] : allIn(found, 'Text'))
    .filter(text => elementsIn(text.children, 'Text').length === 0)
    .map(text => ({
      text: shownText(text),
      color: text.props['color'],
      dimColor: text.props['dimColor'],
      weight: text.props['weight'],
      strikethrough: text.props['strikethrough'],
    }))
}

/** What stands indented inside the element drawn under `key`: how far, and the lines that stand in whole. */
export type ShownInset = { paddingLeft: unknown; lines: string[] }

/** Every box under `key` that stands in from the left, in the order drawn. */
export async function insetsAt(ui: Drawn, key: string): Promise<ShownInset[]> {
  const found = await ui.find({ key })
  return (found === undefined ? [] : allIn(found, 'Box'))
    .filter(box => box.props['paddingLeft'] !== undefined)
    .map(box => ({ paddingLeft: box.props['paddingLeft'], lines: linesOf(box) }))
}

/** What is drawn inside the element under `key`, in the order of its tree: a button as its key in brackets, a text as it reads. */
export async function orderAt(ui: Drawn, key: string): Promise<string[]> {
  const found = await ui.find({ key })
  const inOrder = (element: Element): string[] => {
    if (element.type === 'Button') {
      return [`[${String(element.props['key'])}]`]
    }
    return element.type === 'Text' ? [shownText(element).trim()] : elementsIn(element.children).flatMap(inOrder)
  }
  return found === undefined ? [] : inOrder(found)
}

/** The mark that stands before the value of a setting that is in force. */
const IN_FORCE = '● '

/**
 * A value of a setting's row as drawn: its label, and whether it is the one in force (marked, a
 * text), one to press (a button, with its key) or one that cannot be pressed now (a dim text).
 */
export type ShownValue = { label: string; is: 'in force' | 'to press' | 'stepped back' | 'plain'; key: string | null }

/**
 * The row of values of the setting at `at` of the list, in the order drawn; null where the
 * setting draws none, as one whose file was not read or one in a group kept behind one row.
 * While a press on the setting waits the row holds `undo` and what the press does instead.
 */
export async function shownValues(ui: Drawn, at: number): Promise<ShownValue[] | null> {
  const row = await ui.find({ key: `values:${at}` })
  if (row === undefined) {
    return null
  }
  return elementsIn(row.children).map(value => {
    if (value.type === 'Button') {
      return { label: String(value.props['label']), is: 'to press', key: String(value.props['key']) }
    }
    const text = shownText(value)
    if (text.startsWith(IN_FORCE)) {
      return { label: text.slice(IN_FORCE.length), is: 'in force', key: null }
    }
    return { label: text, is: value.props['dimColor'] === true ? 'stepped back' : 'plain', key: null }
  })
}

/**
 * The row of values of the setting at `at` as the one line it stands on, a button as its label in
 * brackets and the value in force behind its mark; null where the setting draws no row.
 */
export async function valuesLine(ui: Drawn, at: number): Promise<string | null> {
  return (await linesAt(ui, `values:${at}`))?.join(' ') ?? null
}

/** What the setting at `at` of the list draws, as the lines it stands on; null where the view does not draw it. */
export function settingLines(ui: Drawn, at: number): Promise<string[] | null> {
  return linesAt(ui, `setting:${at}`)
}

const SETS_A_VALUE = /^set:\d+:\d+$/

/** The keys of the buttons of the view that set a value of a setting, in the order drawn. */
export async function valueKeys(ui: Drawn): Promise<string[]> {
  return (await viewButtons(ui)).filter(key => SETS_A_VALUE.test(key))
}

/** The places in the list of the settings the view draws, in the order drawn. */
export async function drawnSettings(ui: Drawn): Promise<number[]> {
  return (await ui.findAll({ type: 'Box' }))
    .map(box => /^setting:(\d+)$/.exec(box.key ?? '')?.[1])
    .filter((at): at is string => at !== undefined)
    .map(Number)
}

/** A box as drawn: its key, how it lays out what it holds, and the boxes directly inside it. */
export type ShownBox = { key: string | null; flexDirection: unknown; rowGap: unknown; columnGap: unknown; flexWrap: unknown; holds: ShownBox[] }

function shownBox(box: Element): ShownBox {
  return {
    key: box.props['key'] === undefined ? null : String(box.props['key']),
    flexDirection: box.props['flexDirection'],
    rowGap: box.props['rowGap'],
    columnGap: box.props['columnGap'],
    flexWrap: box.props['flexWrap'],
    holds: elementsIn(box.children, 'Box').map(shownBox),
  }
}

/** The boxes directly inside the element drawn under `key`, each with the boxes it holds, in the order drawn. */
export async function boxesAt(ui: Drawn, key: string): Promise<ShownBox[]> {
  const found = await ui.find({ key })
  return found === undefined ? [] : elementsIn(found.children, 'Box').map(shownBox)
}
