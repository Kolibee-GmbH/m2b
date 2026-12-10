import { atom, read, update } from 'claude-code'
import type { EngineInterface, Register, ResolveInput, Timer } from 'claude-code'

import type {
  BandCandidate,
  BandDueTask,
  BandHealth,
  BandPress,
  BandProposal,
  BandProposals,
  BandReview,
  BandRun,
  BandSession,
  BandSettle,
  KeepForEveryProject,
  BandShows,
  BandSnapshot,
  CurateRefusal,
  EditCopy,
  FolderSwitch,
  PaneView,
  RadarPending,
} from '../types'
import { bandLine, bandRow, belowPrompt, hintRow, standsBelow, topicsGiven } from './band'
import type { BandModel } from './band'
import { tabRow } from './look'
import { launcherPath, m2bHome, machineConfigPath, runM2b } from './m2b'
import { timeOrDay } from './moment'
import { COCKPIT_COMMAND, cockpitCommandText, goToCockpit, goToSession, isCockpitNameFree } from './cockpit'
import { NOTE_COMMAND, note, writeNote } from './note'
import {
  NOTE_FIELD,
  NOTE_PRESS,
  UNDO_NOTE,
  dueOf,
  forgetNoteField,
  giveNoteBack,
  noteWritten,
  takeNote,
} from './note-field'
import type { NoteFieldActions, TakenNote } from './note-field'
import {
  CORRECT_FIELD,
  CORRECT_PRESS,
  UNDO_CORRECT,
  correctionWritten,
  forgetCorrection,
  giveCorrectionBack,
  openCorrection,
  takeCorrection,
  writeCorrection,
} from './correct-field'
import type { CorrectActions, TakenCorrection } from './correct-field'
import { forgetSearchField, searched, takeSearch } from './search-field'
import { EDIT_PRESS, UNDO_EDIT, focusAfterUndo, forgetEdits, giveEditPressBack, openEditCopy, takeEditPress, writeEditCopy } from './edit-copy'
import type { EditActions } from './edit-copy'
import { isInOwnWords, isOwnPrompt, withPrompt } from './own-words'
import {
  AS_A_DIALOG,
  PANE_ID,
  PANE_TITLE,
  REVIEW_COMMAND,
  SEARCH_COMMAND,
  isRun,
  reviewLines,
  reviewPane,
  runOf,
  searchLines,
  searchPane,
  searchPlaced,
  searchStore,
  searchRequest,
  searchSummary,
  showPane,
} from './pane'
import { CLOSED_BY_HAND, closeAnswer, docksFor, startsHere, staysBesideChat } from './pane-seat'
import { BACK_TO_THE_FACT_FILE_KEY, BACK_TO_THE_TOPIC_KEY, FACT_FILE_TAB_KEY, backTabKey, focusKeyAfterTab, focusKeyOnOpen, paneTabs, shownOf } from './pane-tabs'
import type { TabId } from './pane-tabs'
import { plainLine, wholePath } from './plain-text'
import {
  askCoreAgain,
  beginLook,
  countNote,
  forgetSession,
  givenTo,
  lookAtSession,
  lookFailed,
  notesOf,
  sessionIdOf,
} from './session'
import {
  CURATE_PRESS,
  FOLDER_PRESS,
  UNDO_CURATE,
  SESSION_COMMAND,
  UNDO_FOLDER,
  SESSION_PLACED,
  glancePane,
  sessionLines,
  asksPart,
  sessionPane,
} from './session-view'
import type { OthersCount, SessionActions, SessionModel } from './session-view'
import {
  KEEP_ALL,
  PROPOSALS_COMMAND,
  PROPOSALS_PLACED,
  UNDO_ALL,
  isProposals,
  refusedLine,
  parseProposals,
  pressKey,
  proposalLines,
  proposalsPane,
} from './proposals'
import type { AnswersCuration, ProposalActions } from './proposals'
import { REVIEW, undoKey } from './rows'
import type { CurateActions, RowActions } from './rows'
import { shared } from './shared-cache'
import {
  COULD_NOT_LOOK,
  NOT_KNOWN,
  curatingMachineOf,
  healthOf,
  isLessonStanding,
  lessonWordsOf,
  noRunStarted,
  parseRunAfterAnswers,
  parseRunStart,
  statusLine,
  whileCurating,
} from './status-line'
import type { LessonWords, RunStart } from './status-line'
import { parseBandShows, parseBandTasks } from './tasks'
import {
  SETTINGS_COMMAND,
  SETTINGS_IN_A_TERMINAL,
  SETTINGS_PLACED,
  SETTINGS_UNDO,
  askSettings,
  beginChange,
  beginFolderChange,
  beginSettings,
  dropWaitingChange,
  endChange,
  fillSettings,
  foldedTitle,
  forgetSettingsUnless,
  heldSettings,
  holdsChange,
  openSettings,
  pressTurnsSessionSwitchOn,
  readSettings,
  restKey,
  settingsPane,
  startWriting,
  undoChange,
  waits,
} from './settings'
import type { SettingsActions } from './settings'
import {
  beginFactFile,
  beginFacts,
  factFilePane,
  factsOf,
  factsPane,
  factFileNameOf,
  factFileOf,
  fillFactFile,
  fillFacts,
  forgetFactsUnless,
  readFactFile,
  readFacts,
  showKey,
  topicOfFactFile,
} from './facts-tab'
import type { Evidence, FactsActions, FromTopic } from './facts-tab'
import { LOOK_EVERY_MS, lookAtState, noteAnswer } from './session-file'
import {
  NO_LONGER_OPEN,
  TASK_DAYS,
  TITLE_FIELD,
  beginTasks,
  closeChange,
  fillTasks,
  forgetTasksUnless,
  heldTasks,
  isOpenIn,
  noteDoing,
  noteRefusal,
  openChange,
  readTasks,
  takeTitle,
  taskPressKey,
  tasksPane,
} from './tasks-tab'
import type { OpenTask, TaskActions, TaskVerb } from './tasks-tab'
import {
  beginRadar,
  cancelClosing,
  fillRadar,
  forgetRadarUnless,
  heldRadar,
  isOpenOn,
  noteDoing as noteRadarDoing,
  notePendingRefusal,
  noteRadarTool,
  noteRefusal as noteRadarRefusal,
  pendingKey,
  pendingLine,
  noteSourcesAsked,
  noteEntryAsked,
  askText,
  entryAsked,
  noteTurnOnRefusal,
  openClosing,
  OUTCOME_FIELD,
  radarPane,
  radarPressKey,
  readRadar,
  SOURCES_REQUEST,
  RADAR_ADD,
  sourcesAsked,
  takeOutcome,
  TURN_ON_KEY,
  MACHINE_PRESS_KEYS,
  SWEEP_DAILY_KEY,
  THIS_FOLDER_KEY,
  noteFolderRefusal,
  placeCockpit,
  drawnHere,
  noteSweepRefusal,
  beginRead,
  failedOver,
  isRadarOpen,
  isSweeping,
  noteSweepStarted,
  noteSweepStartRefusal,
  readKeptRadar,
  SWEEP_KEY,
  TAB_PRESS_KEYS,
  beginGo,
  beginGoToSession,
  noteGone,
  noteGoneToSession,
} from './radar-tab'
import type { PendingRow, RadarActions, RadarRow, PromptFillOutcome } from './radar-tab'
import { forgetLessonsUnless, isLessonPressKey, lessonPressKey, lessonsPane, noteDropRefusal, noteRewriteAsked, rewriteAsked, rewriteText } from './lessons-view'
import type { LessonActions } from './lessons-view'
import { beginNote, beginSource, evidenceIndexOf, fillSource, forgetSourceUnless, noteOpening, openFile, openingOf, readSource, sourcePane } from './source-view'
import type { SourceActions } from './source-view'
import { beginTopic, fillTopic, forgetTopicUnless, heldTopic, readTopic, topicFactKey, topicNameOf, topicOriginOf, topicPane } from './topic'
import type { TopicActions } from './topic'
import {
  NOTE_COMMAND_LINE,
  NOTE_TOOL,
  NOTE_TOOL_NAME,
  NOT_HANDED_IN,
  ONLY_THE_MAIN_CONVERSATION,
  PROPOSE_COMMAND_LINE,
  PROPOSE_TOOL,
  PROPOSE_TOOL_BESIDE_THE_RADAR,
  PROPOSE_TOOL_NAME,
  RADAR_TOOL,
  RADAR_TOOL_NAME,
  ONLY_THE_MAIN_CONVERSATION_ADDS,
  NOT_DONE_ON_THE_RADAR,
  cockpitPlace,
  isRadarAddOn,
  isRadarSweepRun,
  radarTool,
  radarVerdictFor,
  SEARCH_TOOL,
  SEARCH_TOOL_NAME,
  isHandingInOn,
  noteTextOf,
  noteTool,
  proposeTool,
  searchCommandLineOf,
  searchTool,
  verdictFor,
} from './tools'
import type { Folder } from './tools'

const snapshotAtom = atom({ plugin: 'm2b', key: 'bandSnapshot' } as const, null)
const noticeAtom = atom({ plugin: 'm2b', key: 'bandNotice' } as const, null)
const rowNoticeAtom = atom({ plugin: 'm2b', key: 'rowNotice' } as const, null)
const healthAtom = atom({ plugin: 'm2b', key: 'bandHealth' } as const, null)
const othersAtom = atom({ plugin: 'm2b', key: 'bandOthers' } as const, null)
const pressesAtom = atom({ plugin: 'm2b', key: 'bandPresses' } as const, {})
const versionNoticeAtom = atom({ plugin: 'm2b', key: 'bandVersionNotice' } as const, null)
const runAtom = atom({ plugin: 'm2b', key: 'bandRun' } as const, null)
const proposalsAtom = atom({ plugin: 'm2b', key: 'bandProposals' } as const, null)
// Apart from the band's notice, which is about tasks: the proposals pane draws this one alone.
const proposalsNoticeAtom = atom({ plugin: 'm2b', key: 'bandProposalsNotice' } as const, null)
const paneViewAtom = atom({ plugin: 'm2b', key: 'paneView' } as const, null)
const toastedRunAtom = atom({ plugin: 'm2b', key: 'bandToastedRun' } as const, null)
const ownPromptsAtom = atom({ plugin: 'm2b', key: 'ownPrompts' } as const, [])
// `session.ts` names the same two values and writes them too: a module's reads and writes are
// listed from its own source, so each module that touches a value names it itself.
const sessionAtom = atom({ plugin: 'm2b', key: 'bandSession' } as const, null)
const notesAtom = atom({ plugin: 'm2b', key: 'sessionNotes' } as const, null)
const sessionNoticeAtom = atom({ plugin: 'm2b', key: 'sessionNotice' } as const, null)
const curateNoticeAtom = atom({ plugin: 'm2b', key: 'curateNotice' } as const, null)
// The day chosen below the overview's field `note`, `none` until a value is pressed and again after a note is written.
const noteDayAtom = atom({ plugin: 'm2b', key: 'noteDay' } as const, 'none')
// The command's own account of a start that failed. Its words can name a folder or a machine: they
// are drawn, and never put into the session's state, which holds only that the start failed.
let curateFailure: string | null = null

/** Forgets why the last press on `curate now` started no run. */
async function forgetCurateNotice($: EngineInterface): Promise<void> {
  curateFailure = null
  await update($, curateNoticeAtom, () => null)
}

const REFRESH_EVERY_MS = 60_000
// `m2b band` reaches and reads the task list (two Apple Reminders calls, 20 seconds each by
// default) and, at most every five minutes, probes the calendar within 10 seconds.
const BAND_TIMEOUT_MS = 90_000
// A drop on Apple Reminders is three calls (find, edit the notes, complete), 20 seconds each by default.
const WRITE_TIMEOUT_MS = 90_000
// A press is written only once this is over, so undo takes it back without touching the task list.
const UNDO_WINDOW_MS = 5_000
// m2b's own hooks give a session its topics: before a prompt, and at the start that follows a
// compaction. This long after a prompt, the pane asks what the session holds now, so a topic that
// came in with it shows while the turn still works. A compaction gets no look of its own: where an
// organization manages Claude Code, an installed plugin's hooks on it do not run, and Claude Code
// warns about them in its plugin list. The end of the turn or the next prompt looks instead.
const LOOK_AFTER_GIVING_MS = 3_000
// A session not known right at its start is looked at once more: its start may still be noting.
const SECOND_LOOK_MS = 5_000
// After `/clear` or a resume the session goes on under another id. The pane asks this long after
// the end, and while the session still answers with the ended id, this many times more.
const LOOK_AFTER_NEW_ID_MS = 1_000
const NEW_ID_TRIES = 5
// How long `/m2b-pane` waits for a fresh look before it shows what it holds.
const COMMAND_WAITS_MS = 2_000
// Read by `m2b doctor`: the core cannot see whether Claude Code loaded this module.
const SEEN_FILE = '.local/state/m2b/band-seen.json'
const MANIFEST = '.claude-plugin/plugin.json'

const BAND_ANSWER = ['band', '--json'] as const
// The name the sessions share that answer under. A band from before the one row shares its own
// under `view`, where the status is a line about the inbox and a task due is one to list: neither
// takes the other's answer, while a session still runs the older band.
const SHARED_ANSWER = 'answer'
// The second look before a keep or drop needs the tasks alone, not the status and its probes.
const TASKS_ANSWER = ['band', '--json', '--tasks-only'] as const

/**
 * What one answer of `m2b band --json` draws: the band's rows, the status line, and the version of
 * the installed core, which is the version the launcher runs.
 */
type BandView = {
  snapshot: BandSnapshot
  /** What is wrong with m2b, for the status line; null while nothing is, which clears the line. */
  status: string | null
  version: string | null
  run?: BandRun | null
  proposals?: BandProposals
  /** How m2b itself stands, for the pane; absent where m2b gave no answer to read it from. */
  health?: BandHealth
  /** The machine that curates the store; absent or null where the answer names none. */
  curatingMachine?: string | null
  /** What others wait for, as counts; null where the core could not count them, absent where it gave none. */
  others?: OthersCount | null
}

// The machine that curates the store, from the last answer. A setting's value: it is drawn, and
// never put into the session's state, which every plugin can read.
let curatingMachine: string | null = null
// Each lesson's sentence and the words it was corrected again with, by its name, held as
// `curatingMachine` is: from the answer this session read itself, never in its state nor in the
// answer the sessions share. `readWords` are those of the last read, taken once the read is known
// to be for a store that is set up.
let lessonWords: ReadonlyMap<string, LessonWords> = new Map()
let readWords: ReadonlyMap<string, LessonWords> | null = null

/** Runs jobs one after another, in the order they were queued. */
function serialQueue(): <T>(job: () => Promise<T>) => Promise<T> {
  let tail: Promise<unknown> = Promise.resolve()
  return job => {
    const run = tail.then(job)
    tail = run.catch(() => undefined)
    return run
  }
}

// Where m2b gave no answer, the pane's part about m2b says nothing: what failed is said once, as the task list's error.
const NO_HEALTH: BandHealth = NOT_KNOWN

/** One call for everything the band, the pane and the status line show; whatever fails, it answers a view. */
async function loadView($: EngineInterface, answer: readonly string[] = BAND_ANSWER): Promise<BandView> {
  const outcome = await runM2b($, answer, BAND_TIMEOUT_MS)
  if (!outcome.ok) {
    return { snapshot: failed(`m2b could not read the tasks: ${outcome.error}`), status: COULD_NOT_LOOK, version: null, health: NO_HEALTH }
  }
  let parsed: unknown
  try {
    parsed = JSON.parse(outcome.stdout)
  } catch {
    return { snapshot: failed('m2b band answered something that is not JSON'), status: COULD_NOT_LOOK, version: null, health: NO_HEALTH }
  }
  const fields = isObject(parsed) ? parsed : {}
  // The lessons' words stay in this module: the view goes to the session's state and to the
  // other sessions, and carries the lessons' counts alone. `loadNow` takes them once m2b is set up.
  readWords = lessonWordsOf(fields['status']) ?? readWords
  return {
    snapshot: snapshotOf(fields['tasks'], parseBandShows(fields['band'])),
    status: statusLine(fields['status']),
    version: typeof fields['version'] === 'string' ? fields['version'] : null,
    run: runOf(fields['status']),
    proposals: parseProposals(fields['proposals']),
    health: { ...healthOf(fields['status'], await $.clock.now()), ...editsNotKeptOf(fields['edits_not_kept']) },
    curatingMachine: curatingMachineOf(fields['status']),
    ...othersOf(fields['radar']),
  }
}

/**
 * The radar's counts of the band's answer: nothing where it holds none, as from a core before them,
 * so the counts drawn stay; null where it names an error or another shape, so no stale count stays.
 */
function othersOf(value: unknown): { others?: OthersCount | null } {
  if (value === undefined) {
    return {}
  }
  if (!isObject(value)) {
    return { others: null }
  }
  const counts = [value['asks'], value['promises_due'], value['follow_ups_due'], value['pending']]
  if (!counts.every(count => typeof count === 'number' && Number.isInteger(count) && count >= 0)) {
    return { others: null }
  }
  const [asks, promisesDue, followUpsDue, pending] = counts as number[]
  return { others: { asks: asks ?? 0, promisesDue: promisesDue ?? 0, followUpsDue: followUpsDue ?? 0, pending: pending ?? 0 } }
}

function isOthers(value: unknown): value is OthersCount {
  return isObject(value) && ['asks', 'promisesDue', 'followUpsDue', 'pending'].every(key => Number.isInteger(value[key]))
}

/** The count of editing copies that differ and are not kept; nothing where none is, as from a core before the copies, so the answer the sessions share keeps its shape. */
function editsNotKeptOf(count: unknown): { editsNotKept?: number } {
  return typeof count === 'number' && Number.isInteger(count) && count > 0 ? { editsNotKept: count } : {}
}

function snapshotOf(part: unknown, shows: BandShows | undefined): BandSnapshot {
  try {
    const tasks = parseBandTasks(part)
    if (typeof tasks === 'string') {
      // The settings were answered all the same, and where the band stands decides where this is said.
      return { ...failed(`m2b could not read the tasks: ${tasks}`), ...(shows === undefined ? {} : { shows }) }
    }
    return {
      candidates: tasks.candidates,
      review: tasks.review,
      error: null,
      ...(tasks.due === undefined ? {} : { due: tasks.due }),
      ...(shows === undefined ? {} : { shows }),
    }
  } catch (error) {
    return failed(String((error as Error).message))
  }
}

// Everything that reads or writes the band's rows goes through one queue, so a reload that read
// the tasks before a keep or drop can never land after it. A reload asked for while one waits to
// start is that same reload, forced if any of the requests was; asked for while one runs, it
// queues one more, which reads after the request. However many turns end while m2b is slow, at
// most one reload waits.
const bandJobs = serialQueue()
type WaitingReload = { isForced: boolean; done: Promise<void> }
let waitingReload: WaitingReload | null = null

/** With `isForced` (after this session's own turn or write), the band reads itself, never another session's answer. */
function reload($: EngineInterface, isForced = false): Promise<void> {
  if (waitingReload !== null) {
    waitingReload.isForced ||= isForced
    return waitingReload.done
  }
  const waiting: WaitingReload = { isForced, done: Promise.resolve() }
  waiting.done = bandJobs(() => {
    waitingReload = null
    return loadNow($, waiting.isForced)
  })
  waitingReload = waiting
  return waiting.done
}

/**
 * Puts a snapshot in place of the one held. The machine's settings are not the tasks' state: a
 * snapshot that names none (m2b did not answer, a look at the tasks alone, a write that failed)
 * keeps the ones held, so the band stays where it stands and says its error there.
 */
async function holdSnapshot($: EngineInterface, next: BandSnapshot): Promise<void> {
  await update($, snapshotAtom, held => (next.shows === undefined && held?.shows !== undefined ? { ...next, shows: held.shows } : next))
}

async function loadNow($: EngineInterface, isForced: boolean): Promise<void> {
  const view = await shared($, SHARED_ANSWER, () => loadView($), isView, isForced, hasReadTheTasks)
  // m2b can stop being set up while the call ran; its answer must not draw the band back.
  if (!(await isSetUp($))) {
    await clearBand($)
    return
  }
  await holdSnapshot($, view.snapshot)
  await update($, versionNoticeAtom, () => versionNotice(view.version))
  // An answer a session without the pane stored has no run; it leaves the run line as it was.
  await update($, runAtom, current => (view.run === undefined ? current : view.run))
  // Nor has an answer a session without proposals stored, or one m2b could not give, a word on them.
  await update($, proposalsAtom, current => view.proposals ?? current)
  const wasCurating = (await read($, healthAtom))?.isCurating === true
  await update($, healthAtom, current => view.health ?? current)
  await update($, othersAtom, current => (view.others === undefined ? current : view.others))
  curatingMachine = view.health === undefined ? curatingMachine : (view.curatingMachine ?? null)
  // A run that ended may have applied the corrections a fact file's view names as waiting.
  if (wasCurating && view.health !== undefined && !view.health.isCurating) {
    // Outside the band's queue: the read touches nothing it guards, and the status line waits for it.
    $.clock.after(0, inBackground($, () => readShownFactFileAgain($)))
  }
  // Another session's answer, which this session did not read, leaves the words as they were.
  lessonWords = readWords ?? lessonWords
  readWords = null
  $.ui.status(view.status === null ? undefined : plainLine(view.status))
  await toastFailedRun($, view.run ?? null)
}

/**
 * One line when a curation run failed, once per session and run: the run's start is kept in the
 * session's state, which a reload of the mod keeps too. A run that succeeded says nothing.
 */
async function toastFailedRun($: EngineInterface, run: BandRun | null): Promise<void> {
  if (run?.state !== 'failed' || run.startedAt === null) {
    return
  }
  const startedAt = run.startedAt
  let isNew = false
  await update($, toastedRunAtom, shown => {
    isNew = shown !== startedAt
    return isNew ? startedAt : shown
  })
  if (!isNew) {
    return
  }
  try {
    const started = plainLine(timeOrDay(startedAt, await $.clock.now()))
    $.ui.toast(`m2b: the curation run of ${started} failed; its review task says why, and /m2b-review shows it`, {
      timeoutMs: 10_000,
    })
  } catch {
    // The status line says the run failed all the same.
  }
}

// The version in the manifest of the plugin this module was loaded from, read at session start.
let loadedVersion: string | null = null

async function readLoadedVersion($: EngineInterface): Promise<string | null> {
  try {
    const manifest: unknown = JSON.parse(await $.fs.read(`${$.plugin.root}/${MANIFEST}`))
    if (isObject(manifest) && typeof manifest['version'] === 'string') {
      return manifest['version']
    }
  } catch {
    // Without its own version the band cannot compare, and says nothing about it.
  }
  return null
}

/**
 * A session keeps the band it loaded, also after m2b was updated, while the launcher always runs
 * the installed core. Claude Code loads the installed band with `/reload-plugins` or a new session.
 * A band newer than the installed core comes from a checkout or a project's own install, which a
 * reload would not change, so only an older band says something.
 */
function versionNotice(installed: string | null): string | null {
  if (installed === null || loadedVersion === null || !isOlder(loadedVersion, installed)) {
    return null
  }
  return `This session runs m2b ${loadedVersion} and m2b ${installed} is installed: run /reload-plugins.`
}

/** Whether release `a` comes before release `b`, by `MAJOR.MINOR.PATCH`; anything else compares as not older. */
function isOlder(a: string, b: string): boolean {
  const [left, right] = [releaseNumbers(a), releaseNumbers(b)]
  if (left === null || right === null) {
    return false
  }
  const differing = left.findIndex((part, index) => part !== right[index])
  return differing !== -1 && (left[differing] ?? 0) < (right[differing] ?? 0)
}

function releaseNumbers(version: string): number[] | null {
  const match = /^(\d+)\.(\d+)\.(\d+)$/.exec(version)
  return match === null ? null : match.slice(1).map(Number)
}

function isObject(value: unknown): value is Record<string, unknown> {
  return typeof value === 'object' && value !== null
}

/** A look that could not read the tasks says something about the session that looked, not about the tasks. */
function hasReadTheTasks(view: BandView): boolean {
  return view.snapshot.error === null
}

function isView(value: unknown): value is BandView {
  return (
    isObject(value) &&
    isSnapshot(value['snapshot']) &&
    (value['status'] === null || typeof value['status'] === 'string') &&
    (value['version'] === null || typeof value['version'] === 'string') &&
    // Absent in an answer a session without the pane stored: no run to show, like null.
    (value['run'] === undefined || value['run'] === null || isRun(value['run'])) &&
    (value['proposals'] === undefined || isProposals(value['proposals'])) &&
    (value['health'] === undefined || isHealth(value['health'])) &&
    (value['others'] === undefined || value['others'] === null || isOthers(value['others'])) &&
    (value['curatingMachine'] === undefined || value['curatingMachine'] === null || typeof value['curatingMachine'] === 'string')
  )
}

function isHealth(value: unknown): value is BandHealth {
  return (
    isObject(value) &&
    (value['curation'] === null || typeof value['curation'] === 'string') &&
    Array.isArray(value['troubles']) &&
    value['troubles'].every(trouble => typeof trouble === 'string') &&
    // A band from before the button shared its answer without these: it is not taken, and m2b is asked.
    (value['curates'] === null || typeof value['curates'] === 'boolean') &&
    typeof value['isCurating'] === 'boolean' &&
    (value['lessons'] === undefined || (Array.isArray(value['lessons']) && value['lessons'].every(isLessonStanding))) &&
    (value['editsNotKept'] === undefined || Number.isInteger(value['editsNotKept']))
  )
}

/** The whole shape: a session of another m2b version may have written the shared answer. */
function isSnapshot(value: unknown): value is BandSnapshot {
  return (
    isObject(value) &&
    Array.isArray(value['candidates']) &&
    value['candidates'].every(isCandidate) &&
    (value['review'] === null || isReview(value['review'])) &&
    (value['error'] === null || typeof value['error'] === 'string') &&
    (value['due'] === undefined || (Array.isArray(value['due']) && value['due'].every(isDueTask))) &&
    // An answer that read the tasks names the machine's settings; one that failed may name none.
    (value['shows'] === undefined ? value['error'] !== null : isShows(value['shows']))
  )
}

/**
 * A band from before the band's place shared its answer without one, or without any settings:
 * that answer is not taken, and m2b is asked, so a band never moves to another place because an
 * older session answered last. An answer that could not read the tasks is no other session's to
 * take, whatever settings it names (`hasReadTheTasks`): a band says its own error where it stands
 * (`holdSnapshot`).
 */
function isShows(value: unknown): value is BandShows {
  return (
    isObject(value) &&
    (value['place'] === null || value['place'] === 'above' || value['place'] === 'below' || value['place'] === 'waiting') &&
    (value['dueTasks'] === 'off' || value['dueTasks'] === 'count' || value['dueTasks'] === 'list') &&
    typeof value['topics'] === 'boolean'
  )
}

function isDueTask(value: unknown): value is BandDueTask {
  return isObject(value) && typeof value['id'] === 'string' && typeof value['title'] === 'string' && typeof value['overdue'] === 'boolean'
}

function isCandidate(value: unknown): value is BandCandidate {
  return isObject(value) && typeof value['id'] === 'string' && typeof value['title'] === 'string'
}

function isReview(value: unknown): value is BandReview {
  return (
    isObject(value) &&
    typeof value['id'] === 'string' &&
    typeof value['title'] === 'string' &&
    Array.isArray(value['findings']) &&
    value['findings'].every(finding => typeof finding === 'string') &&
    (value['changes'] === undefined || (Array.isArray(value['changes']) && value['changes'].every(isFactChange))) &&
    (value['told'] === undefined || (Array.isArray(value['told']) && value['told'].every(told => typeof told === 'string'))) &&
    (value['copies'] === undefined ||
      (Array.isArray(value['copies']) &&
        value['copies'].every(copy => isObject(copy) && typeof copy['path'] === 'string' && typeof copy['captures'] === 'number')))
  )
}

function isFactChange(value: unknown): boolean {
  return (
    isObject(value) &&
    typeof value['topic'] === 'string' &&
    typeof value['file'] === 'string' &&
    Array.isArray(value['parts']) &&
    value['parts'].every(part => isObject(part) && typeof part['text'] === 'string' && typeof part['change'] === 'string')
  )
}

async function clearBand($: EngineInterface): Promise<void> {
  await update($, snapshotAtom, () => null)
  await update($, noticeAtom, () => null)
  await update($, rowNoticeAtom, () => null)
  await update($, versionNoticeAtom, () => null)
  await update($, healthAtom, () => null)
  await update($, othersAtom, () => null)
  curatingMachine = null
  lessonWords = new Map()
  readWords = null
  await update($, runAtom, () => null)
  await update($, proposalsAtom, () => null)
  await update($, proposalsNoticeAtom, () => null)
  await turnTo($, null)
  await update($, sessionAtom, () => null)
  await update($, sessionNoticeAtom, () => null)
  await forgetCurateNotice($)
  $.ui.status(undefined)
}

/**
 * Reloads band and status line with one `m2b band` call. Before m2b is set up on this machine (no
 * machine config) or before the core wrote its launcher, it clears both and calls nothing; when m2b
 * cannot say, the status line says it could not look. The minute's refresh takes another session's
 * fresh answer; `isForced`, after this session's own turn, does not.
 */
async function refresh($: EngineInterface, isForced = false): Promise<void> {
  if (!(await isSetUp($))) {
    await clearBand($)
    return
  }
  await reload($, isForced)
}

/**
 * Asks what m2b gave this session, where m2b is set up and this is no curation run. It answers
 * what was said, or null where nothing was asked. Whatever fails, the pane says it could not look.
 */
async function look($: EngineInterface): Promise<BandSession | null> {
  const number = beginLook()
  try {
    return (await isCurationRun($)) || !(await isSetUp($)) ? null : await lookAtSession($, number)
  } catch (error) {
    try {
      return await lookFailed($, number, plainLine(String(error)))
    } catch {
      return null
    }
  }
}

// The looks that wait for their moment; a session start cancels them with the module's other timers.
const lookTimers = new Set<Timer>()

/** A look once `afterMs` are over; `isStart` for the look of a session's start, which may look twice. */
function lookLater($: EngineInterface, afterMs: number, isStart = false): void {
  const timer = $.clock.after(afterMs, () => {
    lookTimers.delete(timer)
    const looked: Promise<unknown> = isStart ? lookAtStart($) : look($)
    looked.catch(() => undefined)
  })
  lookTimers.add(timer)
}

/** The look at a session's start, and one more a little later for a session the first one did not know. */
async function lookAtStart($: EngineInterface): Promise<void> {
  const given = await look($)
  if (given !== null && !given.known && given.error === null) {
    lookLater($, SECOND_LOOK_MS)
  }
}

/**
 * The look after a session ended with `/clear` or a resume. Asked while the session still answers
 * with the ended id, m2b would say what the ended conversation was given, so the look waits for
 * the new id; after the last wait it looks all the same, for a resume into the same session.
 */
function lookUnderNewId($: EngineInterface, ended: string, triesLeft: number): void {
  const timer = $.clock.after(LOOK_AFTER_NEW_ID_MS, () => {
    lookTimers.delete(timer)
    lookUnlessEnded($, ended, triesLeft).catch(() => undefined)
  })
  lookTimers.add(timer)
}

async function lookUnlessEnded($: EngineInterface, ended: string, triesLeft: number): Promise<void> {
  if (triesLeft > 0 && (await sessionIdOf($)) === ended) {
    lookUnderNewId($, ended, triesLeft - 1)
    return
  }
  await lookAtStart($)
}

/**
 * A fresh look, waited for no longer than `limitMs`: a command answers with what is true now, and
 * still answers. False when the look did not come back in time, and what is kept may be older.
 */
async function lookWithin($: EngineInterface, limitMs: number): Promise<boolean> {
  let timer: Timer | undefined
  const limit = new Promise<false>(resolve => {
    try {
      timer = $.clock.after(limitMs, () => resolve(false))
    } catch {
      resolve(false)
    }
  })
  const isFresh = await Promise.race([look($).then(() => true), limit])
  timer?.cancel()
  return isFresh
}

/**
 * Everything the pane's start view draws, as this session holds it now. What was kept for another
 * session id, the one before a `/clear`, counts as not looked at.
 */
async function sessionModel($: EngineInterface): Promise<SessionModel> {
  const session = await sessionIdOf($)
  return {
    given: givenTo(await read($, sessionAtom), session),
    notes: notesOf(await read($, notesAtom), session),
    rowNotice: await read($, rowNoticeAtom),
    folderNotice: await read($, sessionNoticeAtom),
    curateNotice: curateNoticeOf(await read($, curateNoticeAtom)),
    health: await read($, healthAtom),
    others: await read($, othersAtom),
    curatingMachine,
    lessonWords,
    noteDay: (await read($, noteDayAtom)) ?? 'none',
    versionLine: await read($, versionNoticeAtom),
    snapshot: await read($, snapshotAtom),
    proposals: await read($, proposalsAtom),
    presses: await read($, pressesAtom),
    nowMs: await $.clock.now(),
  }
}

/**
 * A press on a tab, by Enter, a click or its letter: the pane turns to that tab's view, or reads it
 * again where it is the one shown, and the focus goes to that tab, drawn as the one shown, so the
 * focus is the one mark in the row. Left at its place in the row of buttons, the focus could stand
 * on a button of the new view that writes. Escape leads to the start view without it: it hands the
 * keyboard back to the prompt.
 */
async function turnByTab($: EngineInterface, to: TabId): Promise<void> {
  const focusKey = focusKeyAfterTab(to)
  if (to === 'overview') {
    await backToStart($, true)
    await focusInPane($, focusKey)
    return
  }
  if (to === 'settings') {
    await showSettings($, focusKey)
    return
  }
  if (to === 'tasks') {
    await showTasks($, focusKey)
    return
  }
  if (to === 'cockpit') {
    await showRadar($, focusKey)
    return
  }
  if (to === 'facts') {
    await showFacts($, focusKey)
    return
  }
  await asDialog($, { kind: to })
  const focusMoved = focusInPane($, focusKey)
  $.clock.after(0, inBackground($, () => refresh($, true)))
  await focusMoved
}

/**
 * Turns the open pane to another of its views, as a dialog. A pane that opened by itself does not
 * close on Escape; opened anew it does, and Escape on the view leads back to the one the pane
 * starts in.
 */
async function asDialog($: EngineInterface, view: PaneView): Promise<void> {
  await turnTo($, view)
  try {
    await $.ui.open(AS_A_DIALOG)
  } catch {
    // The view is turned all the same; the tabs above it lead on.
  }
}

/**
 * The one way the pane's view changes, null for the view it starts in: whatever turns the pane
 * away from a topic drops that topic's lines with it, and away from the settings their values, so
 * no way out of either view can keep them.
 */
async function turnTo($: EngineInterface, view: PaneView | null): Promise<void> {
  // Before the fact file's module forgets: it names the topic a fact file was opened from.
  forgetTopicUnless(view, topicBehind(view))
  forgetSettingsUnless(view)
  forgetTasksUnless(view)
  if (view?.kind !== 'cockpit') {
    // As the settings take back a press on a value: away from the tab, nobody could take it back.
    for (const key of TAB_PRESS_KEYS) {
      await takeBack($, key)
    }
  }
  forgetRadarUnless(view)
  if (view?.kind !== 'lessons') {
    await takeBackLessonDrops($)
  }
  forgetLessonsUnless(view)
  forgetFactsUnless(view)
  forgetSourceUnless(view)
  await update($, paneViewAtom, () => view)
}

/**
 * Turns the pane to one topic and reads its lines from the distillate as it is now. The lines are
 * kept by the module that draws them, never in the session's state, and only for the press that
 * asked: after a tab, a close, another view or a press on another topic nothing is kept for this
 * one, and an answer that arrives then is dropped. The focus goes to the tab that leads back.
 */
async function showTopic($: EngineInterface, name: string, from: TabId = 'overview'): Promise<void> {
  const press = await newPressToken($)
  beginTopic(press, name, from)
  await asDialog($, { kind: 'topic', press, isRead: false })
  // The read does not wait for the focus.
  const focusMoved = focusInPane($, backTabKey(from))
  if (fillTopic(press, await readTopic($, name))) {
    // The lines are the module's; this write is what draws the pane again.
    await update($, paneViewAtom, view => (view !== null && view.kind === 'topic' && view.press === press ? { ...view, isRead: true } : view))
  }
  await focusMoved
}

/**
 * Turns the pane to the tab `Tasks` and reads the open tasks as the list holds them now. As a
 * topic's lines, the titles are kept by the module that draws them, for this opening alone.
 */
async function showTasks($: EngineInterface, focusKey: string | null): Promise<void> {
  const opening = await newPressToken($)
  beginTasks(opening)
  await asDialog($, { kind: 'tasks', press: opening, drawn: 0 })
  const focusMoved = focusInPane($, focusKey)
  await readTasksFor($, opening)
  await focusMoved
}

/** Reads the tasks for the opening `opening` names and draws the tab again; an answer for a tab that was left is dropped. */
async function readTasksFor($: EngineInterface, opening: string): Promise<void> {
  if (fillTasks(opening, await readTasks($))) {
    await drawTasks($, opening)
  }
}

/** Draws the tab of the opening `opening` names again: what its module holds changed. */
async function drawTasks($: EngineInterface, opening: string): Promise<void> {
  await update($, paneViewAtom, view =>
    view !== null && view.kind === 'tasks' && view.press === opening ? { ...view, drawn: view.drawn + 1 } : view,
  )
}

/**
 * The presses on a task's row, each the same press as keep on a candidate, five seconds of undo,
 * then one command: the mark `m2b tasks complete`, Enter in the field `title` `m2b tasks rename`,
 * a day `m2b tasks due`. Written, the tab reads the list again and the band its counts; refused,
 * the row stays and says why until the next press on it. `change` and `close` write nothing: they
 * open and close the field and draw the tab again.
 */
function taskActions($: EngineInterface, opening: string): TaskActions {
  return {
    done: async task => {
      noteRefusal(opening, task.id, null)
      noteDoing(task.id, null)
      await press($, taskPressKey(task.id), 'complete', taskWriteOf($, opening, task, ['complete'], 'complete'), undoKey(task.id))
    },
    undo: async id => {
      await undo($, taskPressKey(id))
      noteDoing(id, null)
      await drawTasks($, opening)
    },
    change: async task => {
      openChange(opening, task)
      await drawTasks($, opening)
      await focusInPane($, TITLE_FIELD)
    },
    close: async id => {
      closeChange(id)
      await drawTasks($, opening)
    },
    rename: async (task, value) => {
      const title = takeTitle(task.id, value)
      if (title === null) {
        return
      }
      noteRefusal(opening, task.id, null)
      noteDoing(task.id, { words: 'renaming', title })
      await press($, taskPressKey(task.id), 'rename', taskWriteOf($, opening, task, ['rename', title], 'rename'), undoKey(task.id))
    },
    redate: async (task, day) => {
      const due = dueOf(day, await $.clock.now()) ?? 'none'
      const label = TASK_DAYS.find(one => one.day === day)?.label ?? day
      noteRefusal(opening, task.id, null)
      noteDoing(task.id, { words: day === 'none' ? 'taking its day away' : `moving to ${label}`, title: task.title })
      await press($, taskPressKey(task.id), 'redate', taskWriteOf($, opening, task, ['due', due], 'move'), undoKey(task.id))
    },
  }
}

/**
 * The write of a press on a task's row: `m2b tasks <verb> -- <id> <value>`, once the task is still
 * open. `--`: with the markdown backend a task id is a file name, and it may start with a dash.
 */
function taskWriteOf($: EngineInterface, opening: string, task: OpenTask, [verb, ...values]: string[], refusedAs: TaskVerb): PressWrite {
  return async () => {
    let refused: string | null = null
    try {
      refused = await whyNotOpen($, task)
      if (refused === null) {
        const outcome = await runM2b($, ['tasks', verb ?? '', '--', task.id, ...values], WRITE_TIMEOUT_MS)
        refused = outcome.ok ? null : outcome.error
      }
    } catch (error) {
      refused = String(error)
    }
    noteDoing(task.id, null)
    if (refused !== null) {
      noteRefusal(opening, task.id, refused, refusedAs)
      await drawTasks($, opening)
      return false
    }
    closeChange(task.id)
    await readTasksFor($, opening)
    return true
  }
}

/**
 * Why a task pressed five seconds ago is not to be completed now, or null where it is still open:
 * another session may have ticked or dropped it meanwhile, and the markdown backend would write a
 * dropped task as completed.
 */
async function whyNotOpen($: EngineInterface, task: OpenTask): Promise<string | null> {
  const now = await readTasks($)
  if (now.state === 'failed') {
    return now.error
  }
  if (now.state === 'read' && isOpenIn(now, task.id)) {
    return null
  }
  return NO_LONGER_OPEN
}

/**
 * Turns the pane to the tab `Cockpit` and reads the radar as the store holds it now. The first lines
 * are the answer the core kept last, with when it was read, and the fresh read replaces them: it
 * waits on `gh`, a Bitbucket Data Center where one is named, the task list and the calendar. As a task's title, who and what are kept by the
 * module that draws them, for this opening alone.
 */
async function showRadar($: EngineInterface, focusKey: string | null, isDialog = true): Promise<void> {
  const opening = await turnToRadar($, isDialog)
  const focusMoved = focusInPane($, focusKey)
  // Counted as opened only where the owner turned to the tab: a pane that opened by itself on it
  // in the Cockpit folder is no visit.
  await readRadarFor($, opening, isDialog)
  await focusMoved
}

/** Turns the pane to the tab `Cockpit` with the answer the core kept last; the opening it names, for the read that follows. */
async function turnToRadar($: EngineInterface, isDialog: boolean): Promise<string> {
  const opening = await newPressToken($)
  beginRadar(opening, await cockpitPlace($), await sessionIdOf($))
  const kept = await readKeptRadar($)
  if (kept !== null) {
    fillRadar(opening, kept)
  }
  const view = { kind: 'cockpit', press: opening, drawn: 0 } as const
  await (isDialog ? asDialog($, view) : turnTo($, view))
  return opening
}

/**
 * The view the pane starts in: in the Cockpit folder, the owner's management session, the tab
 * `Cockpit`, where everything that waits for an answer stands; anywhere else the Overview. The
 * radar is read behind the pane, so neither Escape nor a command waits on `gh`, a Bitbucket server or the calendar,
 * and no visit is counted: the owner did not turn to the tab.
 */
async function turnToStart($: EngineInterface): Promise<void> {
  if (!(await isInCockpitFolder($))) {
    await turnTo($, null)
    return
  }
  const opening = await turnToRadar($, false)
  $.clock.after(0, inBackground($, () => readRadarFor($, opening)))
}

/** Whether `view` is the view the pane starts in (`turnToStart`) in this session's folder. */
async function isStartView($: EngineInterface, view: PaneView | null): Promise<boolean> {
  return startsHere(view, await isInCockpitFolder($))
}

/**
 * Reads the radar for the opening `opening` names and draws the tab again; an answer for a tab that
 * was left is dropped. A read that fails leaves the kept answer drawn, with why. While a sweep runs,
 * the tab reads again until it ends, so the sources' times move as it reads them.
 */
async function readRadarFor($: EngineInterface, opening: string, isOpening = false): Promise<void> {
  const read = beginRead()
  const fresh = await readRadar($, isOpening)
  const shown = heldRadar(opening)
  const look = fresh.state === 'failed' ? failedOver(shown, fresh.error) : fresh
  if (fillRadar(opening, look, read)) {
    await drawRadar($, opening)
    // A read that failed says nothing of the sweep and keeps what was drawn: one that was being followed still is.
    if (look.state === 'read' && isSweeping(look)) {
      followSweep($, opening)
    }
  }
}

// How long the tab waits between two reads while a sweep runs: a run of it takes about a minute.
const SWEEP_LOOK_MS = 20_000
// The opening whose next read during a sweep is set: one at a time, and none once the tab turned away.
let sweepFollowedFor: string | null = null

/** Reads the radar once more after `SWEEP_LOOK_MS` for the opening `opening` names, while the tab stays turned to it. */
function followSweep($: EngineInterface, opening: string): void {
  if (sweepFollowedFor === opening) {
    return
  }
  sweepFollowedFor = opening
  $.clock.after(
    SWEEP_LOOK_MS,
    inBackground($, async () => {
      if (sweepFollowedFor === opening) {
        sweepFollowedFor = null
      }
      if (isRadarOpen(opening)) {
        await readRadarFor($, opening)
      }
    }),
  )
}

async function drawRadar($: EngineInterface, opening: string): Promise<void> {
  await update($, paneViewAtom, view =>
    view !== null && view.kind === 'cockpit' && view.press === opening ? { ...view, drawn: view.drawn + 1 } : view,
  )
}

/**
 * The presses on an entry's row: `close` opens the field `outcome` and `cancel` closes it, both
 * writing nothing; Enter in the field is the same press as keep on a candidate, five seconds of
 * undo, then `m2b radar close <id> --outcome <words>` as the owner's own press, once the entry is
 * still open. Written, the tab reads the radar again; refused, the row stays and says why.
 */
function radarActions($: EngineInterface, opening: string): RadarActions {
  return {
    open: async id => {
      openClosing(opening, id)
      await drawRadar($, opening)
      await focusInPane($, OUTCOME_FIELD)
    },
    cancel: async id => {
      cancelClosing(id)
      await drawRadar($, opening)
    },
    close: async (row, value) => {
      const outcome = takeOutcome(row.id, value)
      if (outcome === null) {
        return
      }
      noteRadarRefusal(opening, row.id, null)
      noteRadarDoing(row.id, { words: 'closing', line: `${row.who}: ${row.text}` })
      await press($, radarPressKey(row.id), 'close', radarCloseOf($, opening, row, outcome), undoKey(row.id))
    },
    undo: async id => {
      await undo($, radarPressKey(id))
      noteRadarDoing(id, null)
      await drawRadar($, opening)
    },
    keep: async row => answerPending($, opening, row, 'keep'),
    drop: async row => answerPending($, opening, row, 'drop'),
    turnOn: async surface => {
      // Asked again of the press itself: the view can be drawn on several surfaces at once.
      // One change of the machine config at a time from this pane: a press on a value in the
      // settings that waits or is being written holds this one off, as it holds off another there.
      const pressed = await read($, pressesAtom)
      if (!pressTurnsSessionSwitchOn(RADAR_ADD, true, surface) || holdsChange() || MACHINE_PRESS_KEYS.some(key => pressed[key] !== undefined)) {
        return
      }
      noteTurnOnRefusal(opening, null)
      await press($, TURN_ON_KEY, 'turn on', radarTurnOnOf($, opening), undoKey(TURN_ON_KEY))
    },
    undoTurnOn: async () => {
      await undo($, TURN_ON_KEY)
      await drawRadar($, opening)
    },
    sweepDaily: async () => {
      // One change of the machine config at a time from this pane, as for `on`.
      const pressed = await read($, pressesAtom)
      if (holdsChange() || MACHINE_PRESS_KEYS.some(key => pressed[key] !== undefined)) {
        return
      }
      noteSweepRefusal(opening, null)
      await press($, SWEEP_DAILY_KEY, 'set daily', radarSweepDailyOf($, opening), undoKey(SWEEP_DAILY_KEY))
    },
    undoSweepDaily: async () => {
      await undo($, SWEEP_DAILY_KEY)
      await drawRadar($, opening)
    },
    useThisFolder: async () => {
      // One change of the machine config at a time from this pane, as for `on` and `daily`.
      const pressed = await read($, pressesAtom)
      if (holdsChange() || MACHINE_PRESS_KEYS.some(key => pressed[key] !== undefined)) {
        return
      }
      // The folder drawn beside the button, not one read again at the press: a shell `cd` moves the session's.
      const here = drawnHere(opening)
      if (here === null) {
        return
      }
      noteFolderRefusal(opening, null)
      await press($, THIS_FOLDER_KEY, 'set the folder', cockpitFolderOf($, opening, here.path), undoKey(THIS_FOLDER_KEY))
    },
    undoThisFolder: async () => {
      await undo($, THIS_FOLDER_KEY)
      await drawRadar($, opening)
    },
    sweep: async () => {
      noteSweepStartRefusal(opening, null)
      await press($, SWEEP_KEY, 'sweep', radarSweepOf($, opening), undoKey(SWEEP_KEY))
    },
    undoSweep: async () => {
      await undo($, SWEEP_KEY)
      await drawRadar($, opening)
    },
    go: async () => {
      if (!beginGo(opening)) {
        return
      }
      await drawRadar($, opening)
      noteGone(opening, await goToCockpit($, 'tab'))
      await drawRadar($, opening)
    },
    goToSession: async session => {
      if (!beginGoToSession(opening, session)) {
        return
      }
      await drawRadar($, opening)
      noteGoneToSession(opening, session, await goToSession($, session))
      await drawRadar($, opening)
    },
    ask: async (row, list) => {
      noteEntryAsked(opening, row.id, await fillAfterTyped($, askText(row, list), entryAsked))
      await drawRadar($, opening)
    },
    setUpSources: async () => {
      noteSourcesAsked(opening, await fillAfterTyped($, SOURCES_REQUEST, sourcesAsked))
      await drawRadar($, opening)
    },
  }
}

/**
 * Puts `text` in the prompt box after what the owner typed, which `replace` would throw away unseen,
 * on a line of its own where the box holds text that does not end in a blank, so the two do not run
 * together; `outcome` says what became of it.
 */
async function fillAfterTyped(
  $: EngineInterface,
  text: string,
  outcome: (isFilled: boolean, refusal: string | undefined) => PromptFillOutcome,
): Promise<PromptFillOutcome> {
  try {
    const typed = (await $.prompt.read()).text
    const gap = typed === '' || /\s$/.test(typed) ? '' : '\n'
    const filled = await $.prompt.fill({ text: `${gap}${text}`, mode: 'append' })
    return outcome(filled.isFilled, filled.refusal)
  } catch {
    // A refused call says nothing of the box: the text may have landed all the same.
    return outcome(false, 'unanswered')
  }
}

/**
 * The write of a press on `on` in the tab: `radar.add` set as the owner's own press, as in the
 * settings; written, the tab reads the radar again and the line goes, refused, it says why.
 */
function radarTurnOnOf($: EngineInterface, opening: string): PressWrite {
  return async () => {
    let refused: string | null
    try {
      const done = await runM2b($, ['settings', 'set', '--', RADAR_ADD.key, 'true'], WRITE_TIMEOUT_MS, undefined, BY_THE_PERSONS_PRESS)
      refused = done.ok ? null : done.error
    } catch (error) {
      refused = String(error)
    }
    if (refused !== null) {
      noteTurnOnRefusal(opening, refused)
      await drawRadar($, opening)
      return false
    }
    await readRadarFor($, opening)
    return true
  }
}

/**
 * The write of a press on `daily` in the tab: `radar.sweep` set to `daily` as a session's call, as a
 * press in the settings writes any switch that lets no session write by itself; written, the tab
 * reads the radar again and the line goes, refused, it says why.
 */
function radarSweepDailyOf($: EngineInterface, opening: string): PressWrite {
  return async () => {
    let refused: string | null
    try {
      const done = await runM2b($, ['settings', 'set', '--', 'radar.sweep', 'daily'], WRITE_TIMEOUT_MS, undefined, FROM_A_SESSION)
      refused = done.ok ? null : done.error
    } catch (error) {
      refused = String(error)
    }
    if (refused !== null) {
      noteSweepRefusal(opening, refused)
      await drawRadar($, opening)
      return false
    }
    await readRadarFor($, opening)
    return true
  }
}

/**
 * The write of a press on `this folder`: `m2b config set cockpit.folder <folder>`, the session's own
 * folder as it was when pressed, as a session's call. Then where the Cockpit is is read again for the
 * tab, which draws the folder as set; refused, the tab says why below the button.
 */
function cockpitFolderOf($: EngineInterface, opening: string, folder: string): PressWrite {
  return async () => {
    let refused: string | null
    try {
      const done = await runM2b($, ['config', 'set', '--', 'cockpit.folder', folder], WRITE_TIMEOUT_MS, undefined, FROM_A_SESSION)
      refused = done.ok ? null : done.error
    } catch (error) {
      refused = String(error)
    }
    if (refused !== null) {
      noteFolderRefusal(opening, refused)
      await drawRadar($, opening)
      return false
    }
    placeCockpit(opening, await cockpitPlace($))
    await drawRadar($, opening)
    return true
  }
}

/**
 * The write of a press on `sweep`: `m2b radar sweep --detach`, which starts the sweep in the
 * background and returns at once, or says one runs already. Started, the part says `sweeping` and the
 * tab reads again after a while, and so on until the sweep ends; refused, it says why.
 */
function radarSweepOf($: EngineInterface, opening: string): PressWrite {
  return async () => {
    let refused: string | null
    try {
      const done = await runM2b($, ['radar', 'sweep', '--detach'], WRITE_TIMEOUT_MS)
      refused = done.ok ? null : done.error
    } catch (error) {
      refused = String(error)
    }
    if (refused !== null) {
      noteSweepStartRefusal(opening, refused)
      await drawRadar($, opening)
      return false
    }
    noteSweepStarted(opening)
    await drawRadar($, opening)
    followSweep($, opening)
    return true
  }
}

/**
 * A press on `keep` or `drop` of an item a sweep could not file: five seconds of undo, then
 * `m2b radar pending keep|drop <id>` as the owner's own press. Written, the tab reads the radar
 * again; refused, the row stays and says why.
 */
async function answerPending($: EngineInterface, opening: string, row: PendingRow, verb: RadarPending): Promise<void> {
  const key = pendingKey(row.id)
  notePendingRefusal(opening, row.id, verb, null)
  noteRadarDoing(key, { words: verb === 'keep' ? 'keeping' : 'dropping', line: pendingLine(row) })
  const write: PressWrite = async () => {
    let refused: string | null
    try {
      const done = await runM2b($, ['radar', 'pending', verb, row.id], WRITE_TIMEOUT_MS, undefined, BY_THE_PERSONS_PRESS)
      refused = done.ok ? null : done.error
    } catch (error) {
      refused = String(error)
    }
    noteRadarDoing(key, null)
    if (refused !== null) {
      notePendingRefusal(opening, row.id, verb, refused)
      await drawRadar($, opening)
      return false
    }
    await readRadarFor($, opening)
    return true
  }
  await press($, radarPressKey(key), verb, write, undoKey(key))
}

/** The write of a close: the entry is looked up again first, since another session may have closed it meanwhile. */
function radarCloseOf($: EngineInterface, opening: string, row: Extract<RadarRow, { kind: 'entry' }>, outcome: string): PressWrite {
  return async () => {
    let refused: string | null = null
    try {
      const now = await readRadar($)
      if (now.state === 'failed') {
        refused = now.error
      } else if (now.state === 'read' && !isOpenOn(now, row.id)) {
        refused = 'it is no longer open on the radar; nothing was written'
      } else {
        const done = await runM2b($, ['radar', 'close', row.id, `--outcome=${outcome}`], WRITE_TIMEOUT_MS, undefined, BY_THE_PERSONS_PRESS)
        refused = done.ok ? null : done.error
      }
    } catch (error) {
      refused = String(error)
    }
    noteRadarDoing(row.id, null)
    if (refused !== null) {
      noteRadarRefusal(opening, row.id, refused)
      await drawRadar($, opening)
      return false
    }
    cancelClosing(row.id)
    await readRadarFor($, opening)
    return true
  }
}

/**
 * Turns the pane to the tab `Facts` and reads what every session starts with and the topics, as
 * the distillate holds them now. Like a topic's lines, they are kept by the module that draws
 * them, for this opening alone.
 */
async function showFacts($: EngineInterface, focusKey: string | null): Promise<void> {
  const opening = await newPressToken($)
  beginFacts(opening)
  await asDialog($, { kind: 'facts', press: opening, drawn: 0 })
  const focusMoved = focusInPane($, focusKey)
  if (fillFacts(opening, await readFacts($))) {
    await redrawn($, 'facts', opening)
  }
  await focusMoved
}

/**
 * The press of the topic whose lines a view leads back to: a fact file opened from a topic, and a
 * source shown from such a file, keep the topic's lines for the way back; null for any other view.
 */
function topicBehind(view: PaneView | null): string | null {
  const file = view?.kind === 'fact' ? view.press : view?.kind === 'source' ? view.from : null
  return file === null ? null : (topicOfFactFile(file)?.press ?? null)
}

/**
 * A press on a fact's row: its file under a tab of its own, read with `m2b source --json`; the
 * focus on the tab that leads back, `Facts` or, for a fact of a topic, the topic's tab.
 */
async function showFactFile($: EngineInterface, file: string, topic: FromTopic | null = null): Promise<void> {
  const opening = await newPressToken($)
  beginFactFile(opening, file, topic)
  await asDialog($, { kind: 'fact', press: opening, drawn: 0 })
  const focusMoved = focusInPane($, topic === null ? backTabKey('facts') : BACK_TO_THE_TOPIC_KEY)
  if (fillFactFile(opening, await readFactFile($, file))) {
    await redrawn($, 'fact', opening)
    // A copy made in an earlier opening of this view, its editor perhaps still open.
    await watchShownCopy($, opening)
  }
  await focusMoved
}

/**
 * A press on an evidence row of the fact file shown as `from`: that source under a tab of its own,
 * read with `m2b source --json --viewer`; the focus on the tab of the fact file, which leads back.
 */
async function showSource($: EngineInterface, from: string, index: number, evidence: Evidence): Promise<void> {
  const opening = await newPressToken($)
  beginSource(opening, from, index, evidence)
  await asDialog($, { kind: 'source', press: opening, from, drawn: 0 })
  const focusMoved = focusInPane($, BACK_TO_THE_FACT_FILE_KEY)
  if (fillSource(opening, await readSource($, evidence.name))) {
    await redrawn($, 'source', opening)
  }
  await focusMoved
}

/**
 * A press on the button of a note a current item names, in the tab `Facts` or in a topic: the
 * note under a tab of its own, read as a fact file's source is. No fact file stands above it, so
 * the focus goes to `back`, the tab that leads back to where the item was drawn. The note's name
 * goes to m2b and nowhere else: the view in the session's state names only the press.
 */
async function showNote($: EngineInterface, note: string, back: TabId): Promise<void> {
  const opening = await newPressToken($)
  beginNote(opening)
  await asDialog($, { kind: 'source', press: opening, from: null, drawn: 0 })
  const focusMoved = focusInPane($, backTabKey(back))
  if (fillSource(opening, await readSource($, note))) {
    await redrawn($, 'source', opening)
  }
  await focusMoved
}

/**
 * The tab of the fact file above a source: the fact file as it was drawn, which its module kept,
 * the focus on the row the source was opened from.
 */
async function backToFactFile($: EngineInterface, from: string): Promise<void> {
  const view = await read($, paneViewAtom)
  const index = view?.kind === 'source' ? evidenceIndexOf(view.press) : null
  await asDialog($, { kind: 'fact', press: from, drawn: 0 })
  await focusInPane($, index === null ? backTabKey('facts') : showKey(index))
  await watchShownCopy($, from)
}

/**
 * The topic's tab above a fact file opened from it: the topic's lines as they were drawn, which
 * their module kept, the focus on the row of the fact the file was opened from.
 */
async function backToTopic($: EngineInterface, fact: string): Promise<void> {
  const topic = topicOfFactFile(fact)
  if (topic === null) {
    return
  }
  await asDialog($, { kind: 'topic', press: topic.press, isRead: heldTopic(topic.press).state !== 'reading' })
  await focusInPane($, topicFactKey(topic.index))
}

function sourceActions($: EngineInterface, press: string): SourceActions {
  return {
    open: async original => {
      // A second press while the viewer is asked for would ask twice.
      if (openingOf(press).state === 'opening' || !noteOpening(press, { state: 'opening' })) {
        return
      }
      await redrawn($, 'source', press)
      if (noteOpening(press, await openFile($, original))) {
        await redrawn($, 'source', press)
      }
    },
  }
}

/** Draws the view of the opening `opening` names again, where it is still shown: what its module holds changed. */
async function redrawn($: EngineInterface, kind: 'facts' | 'fact' | 'source', opening: string): Promise<void> {
  await update($, paneViewAtom, view =>
    view !== null && view.kind === kind && view.press === opening ? { ...view, drawn: view.drawn + 1 } : view,
  )
}

/** The presses in the topic's view of the press `press`: a fact opens its file, a note's button the note. */
function topicActions($: EngineInterface, press: string): TopicActions {
  return {
    details: (index, file) => showFactFile($, file, { press, index }),
    showNote: note => showNote($, note, topicOriginOf(press)),
  }
}

/** The presses in the tab Facts the press `opening` opened: a fact opens its file, a note's button the note, a topic its lines, and the field searches. */
function factsActions($: EngineInterface, opening: string): FactsActions {
  return {
    details: file => showFactFile($, file),
    showNote: note => showNote($, note, 'facts'),
    showTopic: name => showTopic($, name, 'facts'),
    search: value => searchFromFacts($, opening, value),
  }
}

/**
 * Enter in the field `search` of the tab Facts: the store is searched as `/m2b-search` does it.
 * Hits turn the pane to the search's view, the command's own, with the focus on `Facts`, which
 * leads back; no hit, or a search m2b could not make, is said below the field, and the pane stays.
 */
async function searchFromFacts($: EngineInterface, opening: string, value: string): Promise<void> {
  const taken = takeSearch(value)
  if (taken === null) {
    return
  }
  await redrawn($, 'facts', opening)
  const outcome = await searchStore($, taken.text)
  const hits = 'line' in outcome || outcome.search.total === 0 ? null : outcome.search
  const line = 'line' in outcome ? outcome.line : hits === null ? searchSummary(outcome.search) : null
  // A search the field forgot while it ran, at `/clear` or a resume, says nothing and turns nothing.
  if (!searched(taken, line, 'line' in outcome ? 'trouble' : 'quiet')) {
    return
  }
  const view = await read($, paneViewAtom)
  // A pane that turned away while m2b searched is left where it is.
  if (view?.kind !== 'facts' || view.press !== opening) {
    return
  }
  if (hits === null) {
    await redrawn($, 'facts', opening)
    return
  }
  await asDialog($, { kind: 'search', search: hits })
  await focusInPane($, backTabKey('facts'))
}

type SettingsView = Extract<PaneView, { kind: 'settings' }>

/** Changes the settings view of the opening `press` names, which draws the pane again; any other view stays. */
async function turnSettings($: EngineInterface, press: string, change: (view: SettingsView) => SettingsView): Promise<void> {
  await update($, paneViewAtom, view => (view !== null && view.kind === 'settings' && view.press === press ? change(view) : view))
}

/**
 * Draws the settings again after what their module holds changed. A view turned to a group the
 * list no longer has is turned back to the choices, so the tabs name what is drawn below them.
 */
function drawSettings($: EngineInterface, press: string): Promise<void> {
  return turnSettings($, press, view => {
    const isGone = view.aside !== null && foldedTitle(press, view.aside.name) === null
    return { ...view, aside: isGone ? null : view.aside, drawn: view.drawn + 1 }
  })
}

/** Reads the list of the settings for an opening of the view; an answer for a view that was left is dropped. */
async function loadSettings($: EngineInterface, press: string): Promise<void> {
  const asked = askSettings(press)
  if (asked !== null && fillSettings(press, await readSettings($), asked)) {
    await drawSettings($, press)
  }
}

/**
 * Turns the pane to the settings and reads their list, with the focus on the button under
 * `focusKey`. The values are kept by the module that draws them, never in the session's state, and
 * only for this opening of the view.
 */
async function showSettings($: EngineInterface, focusKey: string | null): Promise<void> {
  const press = await newPressToken($)
  beginSettings(press, await thisFolderOf($))
  await asDialog($, { kind: 'settings', press, aside: null, drawn: 0 })
  // The read does not wait for the focus.
  const focusMoved = focusInPane($, focusKey)
  await loadSettings($, press)
  await focusMoved
}

// What the core is told of where a change comes from: it refuses to turn handing in on wherever
// Claude Code started the command, and it knows that by this variable. The mod names it itself,
// so that refusal does not rest on what the child happens to inherit.
const FROM_A_SESSION = { CLAUDECODE: '1' } as const
// What the core is told for the one press that turns handing in on, on its value, and for the close
// of a radar entry in its tab: an empty value, which the core reads as a terminal of the owner's
// own, set over whatever the mod inherited. No other call of the mod carries it.
const BY_THE_PERSONS_PRESS = { CLAUDECODE: '' } as const

/**
 * Writes a press on a switch once its undo window is over, with the core's own command, which
 * refuses whatever is no switch. Then the list is read again for the view that is open now, so it
 * shows what is true, whatever the command said. The band is not waited for; after a change that
 * was written it is read behind the list, because a switch can be about what the band shows.
 */
async function settleSetting($: EngineInterface, token: string): Promise<void> {
  const stillWaited = waits(token)
  const write = startWriting(token)
  if (write === null) {
    // Taken back, or dropped because the list no longer offers the value: the view says what is true.
    await drawOpenSettings($)
    if (stillWaited) {
      // Dropped: `undo` is gone from under the focus, and the values stand again where it stood.
      await focusOffTheValues($)
    }
    return
  }
  let refused: string | null = 'the change could not be started'
  let focusMoved: Promise<void> = Promise.resolve()
  try {
    await drawOpenSettings($)
    // `undo` is gone from under the focus: it goes to a button that sets nothing, never to a value that comes back.
    // The write does not wait for it.
    focusMoved = focusOffTheValues($)
    // `--`: a key and a value are handed on as the core named them, whatever they begin with.
    const from = write.isTurningSessionSwitchOn ? BY_THE_PERSONS_PRESS : FROM_A_SESSION
    // The Cockpit folder is no switch, which `m2b settings set` refuses: `m2b config set` writes it.
    const command = write.isFolder ? ['config', 'set'] : ['settings', 'set']
    const outcome = await runM2b($, [...command, '--', write.key, write.argument], WRITE_TIMEOUT_MS, undefined, from)
    refused = outcome.ok ? null : outcome.error
  } catch (error) {
    refused = plainLine(String(error))
  } finally {
    // Whatever went wrong, the change ends: one left as being written would lock every switch.
    endChange(token, refused)
  }
  await focusMoved
  // The change is over at once in the view; the list follows when it is read. The values are
  // buttons again, which moves every button below them: the focus is asked for once more, and
  // the read does not wait for it.
  await drawOpenSettings($)
  const rests = focusOffTheValues($)
  const open = openSettings()
  if (open !== null) {
    await loadSettings($, open)
  }
  if (refused === null) {
    $.clock.after(0, inBackground($, () => refresh($, true)))
  }
  await rests
}

/** Draws the settings again for the opening the pane shows now, if it shows them. */
async function drawOpenSettings($: EngineInterface): Promise<void> {
  const open = openSettings()
  if (open !== null) {
    await drawSettings($, open)
  }
}

/**
 * Asks Claude Code for the focus of the pane on the button drawn under `key`. Claude Code keeps
 * the focus at its place in the row of buttons when a view is drawn anew, not on its button: left
 * alone, Enter pressed again would land on whatever stands at that place of the new drawing. So
 * where a press turns the pane to another view or changes which buttons the settings draw, the
 * mod says where the focus goes. Where the pane does not hold the
 * keyboard, as after Escape, Claude Code refuses, and the view is as drawn. Never throws.
 */
async function focusInPane($: EngineInterface, key: string | null): Promise<void> {
  if (key === null) {
    return
  }
  try {
    await $.ui.focus({ requestId: PANE_ID, key })
  } catch {
    // The view is drawn all the same.
  }
}

/**
 * Asks for the focus on a button that sets nothing, near the setting that was pressed, where the
 * pane shows the settings to choose; nothing where it shows another view or a group under its own
 * tab, which draws none of those buttons: Claude Code would wait for a key that is not drawn.
 * Never throws: a press is written whatever becomes of the focus.
 */
async function focusOffTheValues($: EngineInterface): Promise<void> {
  try {
    const view = await read($, paneViewAtom)
    if (view?.kind === 'settings' && view.aside === null) {
      await focusInPane($, restKey())
    }
  } catch {
    // The view is drawn all the same.
  }
}

function settingsActions($: EngineInterface, press: string): SettingsActions {
  return {
    showGroup: async name => {
      const title = foldedTitle(press, name)
      if (title === null) {
        return
      }
      // Leaving the values takes back a press that still waits on one: from the group's view nobody could.
      undoChange(press)
      await turnSettings($, press, view => ({ ...view, aside: { name, title }, drawn: view.drawn + 1 }))
      // The group stands under a tab of its own, which holds no button: the focus goes to the tab that leads back.
      await focusInPane($, backTabKey('settings'))
    },
    choose: async (at, place, surface) => {
      // A press on `on` or `daily` in the tab `Cockpit` writes the same file: one change at a time.
      const pressed = await read($, pressesAtom)
      if (MACHINE_PRESS_KEYS.some(key => pressed[key] !== undefined)) {
        return
      }
      const token = await newPressToken($)
      if (beginChange(press, at, place, token, surface)) {
        // A press taken back, or a view that was left, finds nothing to write when this fires.
        $.clock.after(
          UNDO_WINDOW_MS,
          inBackground($, () => settleSetting($, token)),
        )
        await drawSettings($, press)
        // The one button that takes the press back: Enter once more is undo.
        await focusInPane($, SETTINGS_UNDO)
      }
    },
    useThisFolder: async at => {
      // A press in the tab `Cockpit` writes the same file: one change at a time.
      const pressed = await read($, pressesAtom)
      if (MACHINE_PRESS_KEYS.some(key => pressed[key] !== undefined)) {
        return
      }
      const token = await newPressToken($)
      if (beginFolderChange(press, at, token)) {
        $.clock.after(
          UNDO_WINDOW_MS,
          inBackground($, () => settleSetting($, token)),
        )
        await drawSettings($, press)
        await focusInPane($, SETTINGS_UNDO)
      }
    },
    undo: async () => {
      if (undoChange(press)) {
        await drawSettings($, press)
        await focusOffTheValues($)
      }
    },
  }
}

/**
 * What the pane draws below its tabs: the view it is turned to, null for the one it starts in.
 * `bodyColumns` is the width of the pane's body.
 */
async function viewOfPane(
  $: EngineInterface,
  e: ResolveInput,
  view: PaneView | null,
  proposals: BandProposals | null,
  bodyColumns: number,
) {
  if (view === null) {
    return sessionPane($, e, await sessionModel($), sessionActions($), bodyColumns)
  }
  const presses = await read($, pressesAtom)
  switch (view.kind) {
    case 'settings':
      return settingsPane($, e, view, heldSettings(view.press), settingsActions($, view.press), bodyColumns)
    case 'proposals':
      return proposalsPane($, e, proposals, presses, await read($, proposalsNoticeAtom), proposalActions($), await answersCuration($, presses), bodyColumns)
    case 'topic':
      return topicPane($, e, topicNameOf(view.press), heldTopic(view.press), topicActions($, view.press), bodyColumns, await $.clock.now())
    case 'search':
      return searchPane($, e, view.search, bodyColumns)
    case 'tasks':
      return tasksPane($, e, heldTasks(view.press), presses, taskActions($, view.press), bodyColumns)
    case 'cockpit': {
      // In the Cockpit folder the tab is the start view: what m2b asks stands on top of it.
      const isStart = await isInCockpitFolder($)
      const radar = radarPane($, e, view.press, heldRadar(view.press), presses, radarActions($, view.press), bodyColumns, isStart)
      return isStart ? [asksPart($, e, await sessionModel($), sessionActions($), bodyColumns), ...radar] : radar
    }
    case 'facts':
      return factsPane($, e, factsOf(view.press), factsActions($, view.press), bodyColumns, await $.clock.now())
    case 'fact': {
      const correction = {
        pressed: presses[CORRECT_PRESS],
        curation: await answersCuration($, presses),
        actions: correctActions($, view.press),
        edit: { pressed: presses[EDIT_PRESS], actions: editActions($, view.press) },
      }
      return factFilePane($, e, view.press, { show: (index, evidence) => showSource($, view.press, index, evidence) }, correction, bodyColumns)
    }
    case 'source':
      return sourcePane($, e, view.press, sourceActions($, view.press), bodyColumns)
    case 'lessons': {
      const model = await sessionModel($)
      const lessons = { lessons: model.health?.lessons ?? [], words: model.lessonWords, nowMs: model.nowMs }
      return lessonsPane($, e, lessons, presses, lessonActions($), bodyColumns)
    }
    case 'review': {
      const model = {
        snapshot: await read($, snapshotAtom),
        run: await read($, runAtom),
        presses,
        notice: await read($, rowNoticeAtom),
        nowMs: await $.clock.now(),
      }
      return reviewPane($, e, model, rowActions($), bodyColumns)
    }
  }
}

// Where the pane's last drawing sat on each surface, as that surface said. The module's own: after
// a reload of the mod the pane is drawn anew before the person can act on it.
const paneSeats = new Map<string, string>()

/**
 * After a close of the pane has settled. Gone, it sits nowhere. A hook beneath may have kept it
 * open: then its seats stand. Where Claude Code cannot say, the seats go.
 */
async function seatsAfterClose($: EngineInterface): Promise<void> {
  let isStillOpen = false
  try {
    isStillOpen = (await $.ui.panes()).some(pane => pane.id === PANE_ID)
  } catch {
    // Counted as closed.
  }
  if (!isStillOpen) {
    paneSeats.clear()
  }
}

/**
 * Shows the pane as `showPane` does, and sees to a pane it could not show. `showPane` closes that
 * pane itself, and Claude Code leaves a plugin's hooks out of a close the plugin's own code made:
 * what the close hook does for the person's close is done here for the mod's own. The pane starts
 * in its start view when it opens next, and its seats go. A pane it could show gets the focus on
 * the tab of its view (`focusKeyOnOpen`).
 */
async function showInPane(
  $: EngineInterface,
  placedLine: string,
  lines: () => string[],
  staysOpen = false,
): Promise<string> {
  const answer = await showPane($, placedLine, lines, staysOpen)
  if (answer !== placedLine) {
    await turnTo($, null)
    await seatsAfterClose($)
    return answer
  }
  // Behind the answer: the command's text does not wait for the tab to be drawn.
  const shown = shownOf(await read($, paneViewAtom))
  $.clock.after(0, inBackground($, () => focusInPane($, focusKeyOnOpen(shown))))
  return answer
}

/** What the band draws from. How many topics the session was given is looked up only where the band shows it. */
async function bandModel($: EngineInterface): Promise<BandModel> {
  const snapshot = await read($, snapshotAtom)
  return {
    snapshot,
    proposals: await read($, proposalsAtom),
    notice: await read($, noticeAtom),
    topics: snapshot?.shows?.topics === true ? topicsGiven(givenTo(await read($, sessionAtom), await sessionIdOf($))) : 0,
    health: await read($, healthAtom),
  }
}

// When the person's close last led back to the start view. A second close this soon after it is
// the same key pressed twice.
let wentBackAtMs: number | null = null
const SAME_KEY_TWICE_MS = 500

/**
 * Back to the view the pane starts in, for Escape and the tab `Overview`. Beside the
 * chat the pane is opened once more, without the manners of a dialog: each open sets them anew, and
 * a pane that stays must not close on an Escape at the empty prompt. That comes before the view is
 * turned, so a close that arrives meanwhile still meets the other view and leads back as well.
 * Above the prompt the pane stays the dialog it was, so the next Escape closes the block.
 */
async function backToStart($: EngineInterface, isOverview = false): Promise<void> {
  if (staysBesideChat(paneSeats.values())) {
    try {
      await $.ui.open({ id: PANE_ID, title: PANE_TITLE })
    } catch {
      // The pane shows its start view all the same.
    }
  }
  // The tab Overview leads to the Overview also where the pane starts on the Cockpit.
  await (isOverview ? turnTo($, null) : turnToStart($))
  lookLater($, 0)
  $.clock.after(0, inBackground($, () => refresh($, true)))
}

// Whether the pane may still open by itself: once per session, and once more after `/clear` or a
// resume, which go on as another session without a session start. The try is spent when it
// starts: one that fails is not made again in the session, and `/m2b-pane` opens the pane. A reload of
// the mod starts the module anew and tries once more, which opens nothing while the pane is open
// or was closed by hand.
let isOpeningDue = true
// Whether this session's start registered `/cockpit`: where another command holds the name, it did not.
let isCockpitServed = false
// A terminal's drawing said it runs under the fullscreen layout, which is fixed for a session.
let isTerminalFullscreen = false

/** Spends this session's try to open the pane by itself, a moment later: no state is written while a drawing is made. */
function openSoon($: EngineInterface): void {
  isOpeningDue = false
  try {
    $.clock.after(0, () => {
      openByItself($).catch(() => undefined)
    })
  } catch {
    // The band draws all the same; /m2b-pane opens the pane.
  }
}

/**
 * Opens the pane beside the chat without being asked, where m2b is set up and this is no curation
 * run: in the view it starts in, without the keyboard, and not closing on Escape. A pane the
 * terminal is too narrow to draw stays open and appears once it is wider. Not after the person
 * closed it by hand, until they open it again; and a pane that is open is left as it is, since
 * opening it anew would take the manners of a dialog from it.
 */
async function openByItself($: EngineInterface): Promise<void> {
  if ((await isCurationRun($)) || !(await isSetUp($))) {
    return
  }
  if ((await $.store.get(CLOSED_BY_HAND)) === true) {
    return
  }
  if ((await $.ui.panes()).some(pane => pane.id === PANE_ID)) {
    return
  }
  // A pane that closed left its start view behind, so there is no view to turn here. A command
  // that opens the pane in this very moment is retitled without its Escape; its tabs still lead out.
  await $.ui.open({ id: PANE_ID, title: PANE_TITLE })
  // The session in the Cockpit folder is the owner's management session: its pane opens on the
  // Cockpit, with the manners of a pane that opened by itself and without the keyboard.
  if (await isInCockpitFolder($)) {
    await showRadar($, null, false)
  }
}

/**
 * The folder `this folder` in the settings offers: this session's own, where it is not the Cockpit
 * folder already; null where Claude Code names none.
 */
async function thisFolderOf($: EngineInterface): Promise<Folder | null> {
  const { folder, here } = await cockpitPlace($)
  return here !== null && here.path !== folder?.path ? here : null
}

/**
 * Whether this session runs in `cockpit.folder`, that folder itself: a folder below it is another
 * project. Both are read as the core reads a folder, without a slash at the end; one reached through
 * a link counts as another, and its pane opens on the Overview.
 */
async function isInCockpitFolder($: EngineInterface): Promise<boolean> {
  const { folder, here } = await cockpitPlace($)
  return folder !== null && here !== null && here.path === folder.path
}

function sessionActions($: EngineInterface): SessionActions {
  return {
    ...rowActions($),
    ...curateActions($),
    showTopic: name => showTopic($, name),
    switchFolder: async (change, folder) => {
      // What the last press could not write is no longer what the button is about.
      await update($, sessionNoticeAtom, () => null)
      await press($, FOLDER_PRESS, change, folderWrite($, change, folder), UNDO_FOLDER)
    },
    undoFolder: () => undo($, FOLDER_PRESS),
    note: noteFieldActions($),
    showCockpit: () => {
      turnByTab($, 'cockpit').catch(() => undefined)
    },
    showLessons: () => {
      asDialog($, { kind: 'lessons', drawn: 0 }).catch(() => undefined)
    },
  }
}

/** A drop that waits in its undo window, taken back as the pane turns away: nobody could take it back then. */
async function takeBackLessonDrops($: EngineInterface): Promise<void> {
  for (const key of Object.keys(await read($, pressesAtom)).filter(isLessonPressKey)) {
    await takeBack($, key)
  }
}

async function drawLessons($: EngineInterface): Promise<void> {
  await update($, paneViewAtom, view => (view !== null && view.kind === 'lessons' ? { ...view, drawn: view.drawn + 1 } : view))
}

/**
 * The presses in the view of the lessons: `rewrite` puts a request in the prompt box, writing
 * nothing; `drop` waits five seconds for `undo`, then runs `m2b lesson drop <name>` as the owner's
 * own press, and the band reads again, so the lesson says it waits for the next run.
 */
function lessonActions($: EngineInterface): LessonActions {
  return {
    rewrite: async lesson => {
      // The owner's press is what lets a kept lesson replace this one: the core refuses `replaces` without it.
      const permitted = await runM2b($, ['lesson', 'rewrite', '--', lesson.name], WRITE_TIMEOUT_MS, undefined, BY_THE_PERSONS_PRESS)
      if (!permitted.ok) {
        noteRewriteAsked(lesson.name, { line: `m2b could not ask for a rewrite: ${plainLine(permitted.error)}`, isFilled: false })
        await drawLessons($)
        return
      }
      const model = await sessionModel($)
      noteRewriteAsked(lesson.name, await fillAfterTyped($, rewriteText(lesson, model.lessonWords), rewriteAsked))
      await drawLessons($)
    },
    drop: async name => {
      noteDropRefusal(name, null)
      await press($, lessonPressKey(name), 'drop lesson', lessonDropOf($, name), undoKey(lessonPressKey(name)))
    },
    undo: async name => {
      await undo($, lessonPressKey(name))
      await drawLessons($)
    },
  }
}

function lessonDropOf($: EngineInterface, name: string): PressWrite {
  return async () => {
    let refused: string | null
    try {
      // `--`: a lesson is handed on as it is named, whatever it begins with.
      const done = await runM2b($, ['lesson', 'drop', '--', name], WRITE_TIMEOUT_MS, undefined, BY_THE_PERSONS_PRESS)
      refused = done.ok ? null : done.error
    } catch (error) {
      refused = String(error)
    }
    if (refused !== null) {
      noteDropRefusal(name, refused)
      await drawLessons($)
      return false
    }
    return true
  }
}

/**
 * `correct` in the view of the fact file the press `opening` opened: the field opens for that
 * file; Enter takes the text for a press that waits five seconds for `undo`, then writes it as a
 * capture about the file and reads the file again, so the view names the correction as the core
 * found it in the inbox. Undo puts the text back.
 */
function correctActions($: EngineInterface, opening: string): CorrectActions {
  return {
    open: async () => {
      const file = factFileNameOf(opening)
      if (file === '') {
        return
      }
      openCorrection(file)
      await redrawn($, 'fact', opening)
      await focusInPane($, CORRECT_FIELD)
    },
    keep: async value => {
      // A correction whose write has not landed yet keeps the field's press; the text stays in the field.
      if ((await read($, pressesAtom))[CORRECT_PRESS] !== undefined) {
        return
      }
      const taken = takeCorrection(factFileNameOf(opening), value)
      if (taken === null) {
        return
      }
      await press($, CORRECT_PRESS, 'correct', correctionWrite($, taken), UNDO_CORRECT)
    },
    undo: async () => {
      // A press whose window ended while undo was on its way is written: its text stays out of the field.
      if (!(await takeBack($, CORRECT_PRESS))) {
        return
      }
      giveCorrectionBack()
      await redrawn($, 'fact', opening)
      await focusInPane($, CORRECT_FIELD)
    },
  }
}

/**
 * A press on the shown fact file's own tab: the file is read again, with what became of its
 * editing copy, and the band reads again, so the overview counts a copy saved since it last read.
 */
async function readFactFileByItsTab($: EngineInterface): Promise<void> {
  $.clock.after(0, inBackground($, () => refresh($, true)))
  await readShownFactFileAgain($)
}

// While the core makes or opens a copy: a second press on `edit` would start the editor twice.
let isOpeningACopy = false

/**
 * The editing copy of the fact file the press `opening` opened. `edit` has the core make the copy,
 * or find the one there is, and open it; the view reads the file again to name the copy, and the
 * focus goes to the file's own tab, whose press reads it again once the copy is saved. `keep the
 * edit` and `discard` wait five seconds for `undo`, then keep the copy for the next curation run or
 * remove it, and the file is read again.
 */
function editActions($: EngineInterface, opening: string): EditActions {
  const settled = (choice: EditCopy) => async () => {
    // A press of keep or discard whose write has not landed yet keeps the copy as it is.
    if ((await read($, pressesAtom))[EDIT_PRESS] !== undefined) {
      return
    }
    const file = factFileNameOf(opening)
    if (file === '' || !takeEditPress(file)) {
      return
    }
    await press($, EDIT_PRESS, choice, editWrite($, file, choice), UNDO_EDIT)
  }
  return {
    open: async () => {
      const file = factFileNameOf(opening)
      if (file === '' || isOpeningACopy) {
        return
      }
      isOpeningACopy = true
      try {
        await openEditCopy($, file)
      } finally {
        isOpeningACopy = false
      }
      await readShownFactFileAgain($, file)
      await focusInPane($, FACT_FILE_TAB_KEY)
    },
    keep: settled('keep the edit'),
    discard: settled('discard'),
    undo: async () => {
      const choice = (await read($, pressesAtom))[EDIT_PRESS]?.action
      // A press whose window ended while undo was on its way is written: the copy is kept or gone.
      if (!(await takeBack($, EDIT_PRESS))) {
        return
      }
      giveEditPressBack()
      await redrawn($, 'fact', opening)
      await focusInPane($, focusAfterUndo(choice === 'keep the edit' ? 'keep the edit' : 'discard'))
    },
  }
}

/** Keeps or removes the copy, then reads its fact file again where a view of it is shown. */
function editWrite($: EngineInterface, file: string, choice: EditCopy): PressWrite {
  return async () => {
    await writeEditCopy($, file, choice)
    // Outside the band's queue, which this write holds: the read touches nothing it guards.
    $.clock.after(0, inBackground($, () => readShownFactFileAgain($, file)))
    // The band counts the copies not kept, and the inbox, again.
    return true
  }
}

/**
 * Reads the fact file the pane shows again, where it shows one, and `only` where that is given:
 * its lines, the corrections and kept edits that wait, and its editing copy, which it then watches.
 */
async function readShownFactFileAgain($: EngineInterface, only?: string): Promise<void> {
  const view = await read($, paneViewAtom)
  const file = view?.kind === 'fact' ? factFileNameOf(view.press) : ''
  if (view?.kind !== 'fact' || file === '' || (only !== undefined && file !== only)) {
    return
  }
  if (fillFactFile(view.press, await readFactFile($, file))) {
    await redrawn($, 'fact', view.press)
  }
  await watchShownCopy($, view.press)
}

// How often the time of an editing copy's last save is looked at while its fact file is shown.
const COPY_LOOK_MS = 2_000

/**
 * The editing copy watched: the opening of the fact file's view it belongs to, its path, the time
 * of its last save at the last look (null before the first, or where it cannot be looked at), and
 * the number of the chain of looks that watches it. Held by this module alone: the path names the
 * file. A copy made again at the same path after a keep or discard gets a chain of its own, and a
 * look of an older chain ends.
 */
let watched: { opening: string; copy: string; savedAtMs: number | null; chain: number } | null = null
let chains = 0

/**
 * Watches the editing copy of the fact file the opening `opening` shows, where it has one: every
 * two seconds the time of its last save is looked at (`$.fs.stat`, no call of m2b), and when it
 * changed the file is read again and the band with it, so a save in the editor shows `keep the
 * edit` without a press. A new chain knows no time yet, so its first look reads the file once: a
 * save between a read and the first look is not lost. It stops once the view is left or the copy
 * is gone; where a hook refuses the look, the press on the file's tab stays the way.
 */
async function watchShownCopy($: EngineInterface, opening: string): Promise<void> {
  const look = factFileOf(opening)
  const copy = look.state === 'read' ? look.edit.copy : null
  if (copy === null) {
    watched = watched?.opening === opening ? null : watched
    return
  }
  if (watched?.opening === opening && watched.copy === copy) {
    return
  }
  chains += 1
  const chain = chains
  watched = { opening, copy, savedAtMs: null, chain }
  $.clock.after(COPY_LOOK_MS, inBackground($, () => lookAtCopy($, chain)))
}

/** One look of the chain `chain` at its copy; the next is scheduled while the chain is the one watching. */
async function lookAtCopy($: EngineInterface, chain: number): Promise<void> {
  const mine = watched
  if (mine === null || mine.chain !== chain) {
    return
  }
  const view = await read($, paneViewAtom)
  if (view?.kind !== 'fact' || view.press !== mine.opening) {
    watched = watched?.chain === chain ? null : watched
    return
  }
  const savedAtMs = await savedAt($, mine.copy)
  try {
    // A stat refused before and now says nothing new; the first look of a chain that can look reads once.
    if (watched?.chain === chain && savedAtMs !== null && savedAtMs !== mine.savedAtMs) {
      // The time this look saw is the next look's start: a save during the read below is seen then.
      mine.savedAtMs = savedAtMs
      $.clock.after(0, inBackground($, () => refresh($, true)))
      await readShownFactFileAgain($)
    }
  } finally {
    if (watched?.chain === chain) {
      $.clock.after(COPY_LOOK_MS, inBackground($, () => lookAtCopy($, chain)))
    }
  }
}

/** The time of the last save of `copy`, null where it cannot be looked at. */
async function savedAt($: EngineInterface, copy: string): Promise<number | null> {
  try {
    return (await $.fs.stat(copy)).mtimeMs
  } catch {
    return null
  }
}

/** Writes the correction Enter took, then reads its fact file again where a view of it is shown. */
function correctionWrite($: EngineInterface, taken: TakenCorrection): PressWrite {
  return async () => {
    const refused = await writeCorrection($, taken)
    correctionWritten(taken, refused)
    if (refused === null) {
      // Outside the band's queue, which this write holds: the read touches nothing it guards.
      $.clock.after(0, inBackground($, () => readShownFactFileAgain($, taken.file)))
    }
    // The band counts the capture in the inbox.
    return refused === null
  }
}

/** Forgets what was typed into the pane's fields: the field `note`, with its day back to `no day`, every correction, what a press on an editing copy could not do, and the field `search`. */
async function forgetTypedFields($: EngineInterface): Promise<void> {
  forgetCorrection()
  forgetEdits()
  forgetSearchField()
  forgetNoteField()
  await update($, noteDayAtom, () => 'none')
  // The tab Facts, shown, draws its field empty at once, without a search that was running.
  const view = await read($, paneViewAtom)
  if (view?.kind === 'facts') {
    await redrawn($, 'facts', view.press)
  }
}

/**
 * The field `note`: Enter takes the text for a press that waits five seconds for `undo`, as keep
 * and drop do, and then writes it with a task due the day chosen; the session counts it and the
 * status line reads again, as after `/m2b-note`. Undo puts the text and its day back.
 */
function noteFieldActions($: EngineInterface): NoteFieldActions {
  return {
    keep: async value => {
      // A note whose write has not landed yet keeps the field's press; the text stays in the field.
      if ((await read($, pressesAtom))[NOTE_PRESS] !== undefined) {
        return
      }
      const taken = takeNote(value, (await read($, noteDayAtom)) ?? 'none')
      if (taken === null) {
        return
      }
      await press($, NOTE_PRESS, 'note', noteWrite($, taken), UNDO_NOTE)
    },
    undo: async () => {
      // A press whose window ended while undo was on its way is written: its text stays out of the field.
      if (!(await takeBack($, NOTE_PRESS))) {
        return
      }
      const day = giveNoteBack()
      if (day !== null) {
        await update($, noteDayAtom, () => day)
        await focusInPane($, NOTE_FIELD)
      }
    },
    chooseDay: async day => {
      await update($, noteDayAtom, () => day)
      // The pressed value becomes text; left in place the focus would stand on the next value, and
      // what follows a day is the text.
      await focusInPane($, NOTE_FIELD)
    },
  }
}

/**
 * Writes the note Enter took, held here and not read again when the write comes: a write that waits
 * behind a read of the band still writes what was pressed, and only undo, through the press's token,
 * takes it back.
 */
function noteWrite($: EngineInterface, taken: TakenNote): PressWrite {
  return async () => {
    const outcome = await writeNote($, taken.text, dueOf(taken.day, await $.clock.now()), () => isSetUp($))
    noteWritten(taken, outcome)
    if (!outcome.isWritten) {
      return false
    }
    await update($, noteDayAtom, () => 'none')
    await countNote($)
    return true
  }
}

/** The press on `curate now`, the same in every view that offers the button. */
function curateActions($: EngineInterface): CurateActions {
  return {
    curateNow: async () => {
      // Why the last start began no run is no longer what the button is about.
      await forgetCurateNotice($)
      await press($, CURATE_PRESS, 'curate', curateWrite($), UNDO_CURATE)
    },
    undoCurate: () => undo($, CURATE_PRESS),
  }
}

/** What the view of the proposals says of the answers that wait: how curation stands, and the press on `curate now`. */
async function answersCuration($: EngineInterface, presses: Record<string, BandPress>): Promise<AnswersCuration> {
  return {
    health: await read($, healthAtom),
    curatingMachine,
    notice: curateNoticeOf(await read($, curateNoticeAtom)),
    pressed: presses[CURATE_PRESS],
    actions: curateActions($),
  }
}

// How long after a start the run's record is read: by then the run has written that it is under way.
const RUN_SHOWS_AFTER_MS = 3_000

/**
 * Starts one curation run in the background with the core's own command, which answers at once
 * whether a run started: it runs also while curation is paused, and starts none while a run is
 * under way or on a machine that does not curate. A run that started is said at once, before its
 * record says so, and the band is read again a moment later; a press that started none says why,
 * in the command's words.
 */
function curateWrite($: EngineInterface): PressWrite {
  return async () => {
    const start = await startedRun($, CURATE_NOW_CALL, parseRunStart)
    if (start.isStarted) {
      await sayCurating($)
      return false
    }
    curateFailure = start.reason
    await update($, curateNoticeAtom, () => start.refusal)
    // Most often a run is under way that this session had not read of yet: the look says so, and the button goes.
    $.clock.after(
      0,
      inBackground($, () => refresh($, true)),
    )
    return false
  }
}

/** A run started: the pane says so at once, and the band is read again once the run's record says it too. */
async function sayCurating($: EngineInterface): Promise<void> {
  await update($, healthAtom, health => (health === null ? health : whileCurating(health)))
  $.clock.after(
    RUN_SHOWS_AFTER_MS,
    inBackground($, () => refresh($, true)),
  )
}

// A run now, whatever is due; and a run only where the answers to the proposals call for one.
const CURATE_NOW_CALL = ['curate', '--force', '--detach', '--json'] as const
const AFTER_ANSWERS_CALL = ['curate', '--detach', '--after-answers', '--json'] as const

/**
 * Asks the core for one run in the background and reads its answer with `parse`. A command that
 * failed, threw or answered something else started none.
 */
async function startedRun<Start>(
  $: EngineInterface,
  call: readonly string[],
  parse: (stdout: string) => Start | null,
): Promise<Start | RunStart> {
  const failed = (reason: string): RunStart => ({ isStarted: false, refusal: 'failed', reason })
  try {
    const outcome = await runM2b($, call, WRITE_TIMEOUT_MS)
    if (!outcome.ok) {
      return failed(outcome.error)
    }
    return parse(outcome.stdout) ?? failed('m2b answered something that is not the start of a run')
  } catch (error) {
    return failed(String(error))
  }
}

/**
 * Once an answer to a proposal is written and the band has read again: where no proposal waits
 * any more and answers wait for a run, asks the core for the run that files what was kept. The
 * core decides from the store whether one is due, so answers of other sessions and machines count
 * like this one's, and it starts none while curation is paused or the setting is off. It is not
 * asked on a machine that does not curate, nor while a run is under way, nor while a press on
 * `curate now` waits or is being written: that press starts the run itself, or the person took it
 * back. Where the answers call for no run nothing is said; a start that failed is said like a
 * press on `curate now` that started none.
 */
async function runAfterAnswers($: EngineInterface): Promise<void> {
  const proposals = await read($, proposalsAtom)
  const health = await read($, healthAtom)
  if (proposals === null || proposals.error !== null || proposals.waiting.length > 0 || proposals.answered === 0) {
    return
  }
  if (health?.curates === false || health?.isCurating === true) {
    return
  }
  if ((await read($, pressesAtom))[CURATE_PRESS] !== undefined) {
    return
  }
  await forgetCurateNotice($)
  const start = await startedRun($, AFTER_ANSWERS_CALL, parseRunAfterAnswers)
  if (start.isStarted) {
    await sayCurating($)
    return
  }
  if (start.refusal === 'none-due') {
    return
  }
  curateFailure = start.reason
  await update($, curateNoticeAtom, () => start.refusal)
}

/** What the pane says of the last press that started no run, null where there is none. */
function curateNoticeOf(refusal: CurateRefusal | null): string | null {
  return refusal === null ? null : noRunStarted(refusal, curateFailure)
}

/**
 * Turns the distillate off or on for `folder`, which is handed to m2b as m2b named it: the
 * command's own default is the folder its process runs in, and that need not be the one the pane's
 * answer was about. Whatever the command said, the session is asked again, so the view shows what
 * is true now. The band holds nothing this changes and is not read again.
 */
function folderWrite($: EngineInterface, change: FolderSwitch, folder: string): PressWrite {
  return async () => {
    const failed = (reason: string): string =>
      change === 'off'
        ? `m2b could not be turned off in ${wholePath(folder)}: ${reason}`
        : `m2b could not be turned on under ${wholePath(folder)}: ${reason}`
    try {
      // `--`: a folder is handed on as it is named, whatever it begins with.
      const outcome = await runM2b($, ['distillate', change, '--', folder], WRITE_TIMEOUT_MS)
      await update($, sessionNoticeAtom, () => (outcome.ok ? null : failed(outcome.error)))
      await look($)
    } catch (error) {
      await update($, sessionNoticeAtom, () => failed(String(error)))
    }
    return false
  }
}

/**
 * For timers: the work runs unawaited, so anything it throws ends here, and the status line says
 * the band could not look instead of keeping a state it no longer knows.
 */
function inBackground($: EngineInterface, work: () => Promise<void>): () => void {
  return () => {
    work().catch(() => {
      try {
        $.ui.status(COULD_NOT_LOOK)
      } catch {
        // Nothing left to tell; the next refresh tries again.
      }
    })
  }
}

/**
 * Set up means the machine config exists, as the core reads it, and the core has written its
 * launcher, which it does at its first session start after setup. A store that is set up but
 * cannot be read is not "not set up": the band shows the error.
 */
async function isSetUp($: EngineInterface): Promise<boolean> {
  const [launcher, config] = [await launcherPath($), await machineConfigPath($)]
  return (
    launcher !== undefined && config !== undefined && (await $.fs.exists(config)) && (await $.fs.exists(launcher))
  )
}

/** The line a command answers when it cannot run yet, or null when m2b is set up here. */
async function notSetUpLine($: EngineInterface, what: string): Promise<string | null> {
  try {
    return (await isSetUp($)) ? null : `${what}: m2b is not set up on this machine; /m2b:m2b sets it up`
  } catch (error) {
    return `${what}: could not look whether m2b is set up: ${plainLine(String(error))}`
  }
}

/**
 * Notes that this session runs the band, which `m2b doctor` reports; nothing that fails changes
 * anything, a read of the environment Claude Code refuses once the mod is unloaded included.
 */
async function noteSeen($: EngineInterface): Promise<void> {
  try {
    const home = await m2bHome($)
    if (home !== undefined) {
      await $.fs.write(`${home}/${SEEN_FILE}`, JSON.stringify({ seenAt: new Date(await $.clock.now()).toISOString() }))
    }
  } catch {
    // The band runs all the same; doctor then says it has not seen it.
  }
}

/** A fenced model step of a curation run loads this plugin too; the band stays out of it. */
async function isCurationRun($: EngineInterface): Promise<boolean> {
  return (await $.env.get('M2B_CURATION_RUN')) === '1'
}

// This module's timers. A reload of the mod cancels them; session start, which runs again then, starts them anew.
let minuteTimer: Timer | null = null
// The look at what the session does, for the radar (`session-file.ts`).
let sessionTimer: Timer | null = null
const undoTimers = new Map<string, Timer>()
const lockTimers = new Map<string, Timer>()

// The longest a write holds its row: the write and the reload after it, each to its time limit.
const WRITE_LOCK_MS = WRITE_TIMEOUT_MS + BAND_TIMEOUT_MS

// Tells this module's presses apart from those of an earlier load of the mod, which share `$.state`.
let pressCount = 0

async function newPressToken($: EngineInterface): Promise<string> {
  pressCount += 1
  return `${await $.clock.now()}-${pressCount}`
}

/** The presses without `id`'s, when it is still the press `token` names; a later press on the row stays. */
function withoutPress(presses: Record<string, BandPress>, id: string, token: string): Record<string, BandPress> {
  return presses[id]?.token === token
    ? Object.fromEntries(Object.entries(presses).filter(([pressed]) => pressed !== id))
    : presses
}

/** Releases the row of a press still writing at its deadline, so a write that never returns cannot lock it for good. */
function releaseAtDeadline($: EngineInterface, id: string, pressed: BandPress, nowMs: number): void {
  const remainingMs = Math.max(0, (pressed.deadlineMs ?? nowMs) - nowMs)
  lockTimers.get(id)?.cancel()
  lockTimers.set(
    id,
    $.clock.after(
      remainingMs,
      inBackground($, async () => {
        await update($, pressesAtom, presses => withoutPress(presses, id, pressed.token))
      }),
    ),
  )
}

/**
 * At session start, which also runs when the mod is loaded again: a press still in its undo window
 * is forgotten, since its timer went with the old module and nothing was written. A press already
 * writing keeps its row locked until that write ends or its deadline passes: the old module's write
 * may still be under way, and a second press on the row would not queue behind it.
 */
async function carryPressesOver($: EngineInterface): Promise<void> {
  const nowMs = await $.clock.now()
  let writing: [string, BandPress][] = []
  await update($, pressesAtom, presses => {
    writing = Object.entries(presses).filter(
      ([, pressed]) => pressed.phase === 'writing' && (pressed.deadlineMs ?? 0) > nowMs,
    )
    return Object.fromEntries(writing)
  })
  for (const [id, pressed] of writing) {
    releaseAtDeadline($, id, pressed, nowMs)
  }
}

/** What a press writes once its undo window is over. It never rejects, and answers whether the band reads again. */
type PressWrite = () => Promise<boolean>

/**
 * `ids` are the proposals a press on keep all stands for. `afterReload` runs once the write has
 * landed and the band has read again, with the row released: what follows from the new state.
 */
type PressOptions = { ids?: string[]; afterReload?: () => Promise<void> }

/**
 * A press on keep or drop writes nothing yet: the row offers undo for a few seconds, and only then
 * is the task completed or dropped, or the proposal answered. Taking a press back is forgetting it,
 * so a crash, a closed session or a reload of the mod during those seconds leaves everything as it
 * was, and an item another session settles meanwhile is caught when the write comes. `ids` are the
 * proposals a press on keep all stands for.
 *
 * The focus goes to the row's `undo`, drawn under `undoKey` once the press waits: Enter pressed
 * again takes the press back. Left at its place in the row of buttons, it would stand on `undo`
 * after keep and, after drop, on keep of the row below, since the pressed row draws one button
 * where it drew two.
 */
async function press(
  $: EngineInterface,
  id: string,
  action: BandPress['action'],
  write: PressWrite,
  undoKey: string,
  { ids, afterReload }: PressOptions = {},
): Promise<void> {
  const token = await newPressToken($)
  const pressed: BandPress = { action, phase: 'waiting', token, ...(ids === undefined ? {} : { ids }) }
  let isClaimed = false
  await update($, pressesAtom, presses => {
    isClaimed = presses[id] === undefined
    return isClaimed ? { ...presses, [id]: pressed } : presses
  })
  if (isClaimed) {
    undoTimers.set(
      id,
      $.clock.after(
        UNDO_WINDOW_MS,
        inBackground($, () => settle($, id, token, write, afterReload)),
      ),
    )
    await focusInPane($, undoKey)
  }
}

async function undo($: EngineInterface, id: string): Promise<void> {
  await takeBack($, id)
}

/** Takes a press back while it waits; answers whether it did, false once its write has begun. */
async function takeBack($: EngineInterface, id: string): Promise<boolean> {
  let isUndone = false
  await update($, pressesAtom, presses => {
    const pressed = presses[id]
    isUndone = pressed?.phase === 'waiting'
    return pressed !== undefined && isUndone ? withoutPress(presses, id, pressed.token) : presses
  })
  if (isUndone) {
    undoTimers.get(id)?.cancel()
    undoTimers.delete(id)
  }
  return isUndone
}

/**
 * Writes a press once its undo window is over. The row stays locked until the reload after the
 * write has landed, so a second press cannot meet the old row.
 */
async function settle(
  $: EngineInterface,
  id: string,
  token: string,
  write: PressWrite,
  afterReload?: () => Promise<void>,
): Promise<void> {
  undoTimers.delete(id)
  const deadlineMs = (await $.clock.now()) + WRITE_LOCK_MS
  let isStillPressed = false
  await update($, pressesAtom, presses => {
    const pressed = presses[id]
    isStillPressed = pressed?.token === token && pressed.phase === 'waiting'
    return pressed !== undefined && isStillPressed
      ? { ...presses, [id]: { ...pressed, phase: 'writing', deadlineMs } satisfies BandPress }
      : presses
  })
  if (!isStillPressed) {
    return
  }
  let hasReadAgain = false
  try {
    // Written: whatever the reload does, the band no longer says the write failed.
    if (await bandJobs(write)) {
      await reload($, true)
      hasReadAgain = true
    }
  } finally {
    await update($, pressesAtom, presses => withoutPress(presses, id, token))
  }
  if (hasReadAgain) {
    await afterReload?.()
  }
}

/**
 * Completes or drops a candidate after reading the list again: a candidate another session settled
 * meanwhile is left alone, and the band says so.
 */
function taskWrite($: EngineInterface, candidate: BandCandidate, action: BandSettle): PressWrite {
  return async () => {
    try {
      return await settleNow($, candidate, action)
    } catch (error) {
      await holdSnapshot($, failed(`m2b could not ${verbOf(action)} "${nameOf(candidate)}": ${String(error)}`))
      return false
    }
  }
}

async function settleNow($: EngineInterface, candidate: BandCandidate, action: BandSettle): Promise<boolean> {
  // What the last press could not write is not cleared here: it stands until the next press, and
  // a write may land seconds after a refusal that no press has followed.
  const { snapshot } = await loadView($, TASKS_ANSWER)
  if (snapshot.error !== null) {
    await holdSnapshot($, snapshot)
    return false
  }
  const current = snapshot.candidates
  const fresh = snapshot.review
  // `ok` on the review closes it the way keep closes a candidate.
  if (!current.some(open => open.id === candidate.id) && fresh?.id !== candidate.id) {
    await update($, rowNoticeAtom, () => `Already settled in another session, nothing written: ${nameOf(candidate)}`)
    await update($, snapshotAtom, old => (old === null ? old : { ...old, candidates: current, review: fresh }))
    return false
  }
  // A run that ended since the review was drawn rewrote it under the same id: what was pressed on
  // is not what would be closed.
  if (fresh !== null && fresh.id === candidate.id && isOtherReview(candidate, fresh)) {
    await update($, rowNoticeAtom, () => `The review changed since it was drawn, nothing written: ${nameOf(candidate)}`)
    await update($, snapshotAtom, old => (old === null ? old : { ...old, candidates: current, review: fresh }))
    return false
  }
  // `--`: with the markdown backend a task id is a file name, and it may start with a dash.
  const outcome = await runM2b($, ['tasks', action, '--', candidate.id], WRITE_TIMEOUT_MS)
  if (!outcome.ok) {
    await holdSnapshot($, failed(`m2b could not ${verbOf(action)} "${nameOf(candidate)}": ${outcome.error}`))
    return false
  }
  return true
}

/** What a pressed row is called in what m2b says of it: the review as the pane calls it, a candidate or a question by its title. */
function nameOf(pressed: BandCandidate): string {
  return Array.isArray((pressed as Partial<BandReview>).findings) ? REVIEW : pressed.title
}

/** Whether the review pressed on holds other findings than the one read now; unknown counts as the same. */
function isOtherReview(pressed: BandCandidate, fresh: BandReview): boolean {
  const findings = (pressed as Partial<BandReview>).findings
  return Array.isArray(findings) && findings.join('\n\n') !== fresh.findings.join('\n\n')
}

function rowActions($: EngineInterface): RowActions {
  return {
    press: async (candidate, action) => {
      // What the last press could not write is said until the next press there.
      await update($, rowNoticeAtom, () => null)
      await press($, candidate.id, action, taskWrite($, candidate, action), undoKey(candidate.id))
    },
    undo: id => undo($, id),
  }
}

/**
 * Answers proposals with `m2b proposals keep` or `drop`, which adds the answers and leaves the
 * filing to the next curation run. No second look comes first: the command itself refuses an
 * answer where another one stands, from another session or machine, and what it says to that stays
 * as the notice. Whatever it answered, the band reads again, so the rows are those that still wait.
 */
function proposalWrite($: EngineInterface, proposals: BandProposal[], action: BandSettle | KeepForEveryProject): PressWrite {
  return async () => {
    const verb = verbOf(action)
    const said = action === 'every-project' ? 'keep for every project' : verb
    try {
      const ids = proposals.map(proposal => proposal.id)
      const flags = action === 'every-project' ? ['--every-project'] : []
      const outcome = await runM2b($, ['proposals', verb, ...flags, ...ids], WRITE_TIMEOUT_MS)
      if (!outcome.ok) {
        await update($, proposalsNoticeAtom, () => refusedLine(proposals, said, outcome.error))
      }
    } catch (error) {
      await update($, proposalsNoticeAtom, () => refusedLine(proposals, said, String(error)))
    }
    return true
  }
}

function proposalActions($: EngineInterface): ProposalActions {
  // In the queue of the band's reads and writes: a look asked for meanwhile reads after the start, never over it.
  const afterReload = (): Promise<void> => bandJobs(() => runAfterAnswers($))
  return {
    answer: async (proposal, action) => {
      // What the last answer could not write is said until the next press there.
      await update($, proposalsNoticeAtom, () => null)
      await press($, pressKey(proposal.id), action, proposalWrite($, [proposal], action), undoKey(proposal.id), { afterReload })
    },
    keepAll: async proposals => {
      await update($, proposalsNoticeAtom, () => null)
      await press(
        $,
        KEEP_ALL,
        'complete',
        proposalWrite($, proposals, 'complete'),
        UNDO_ALL,
        { ids: proposals.map(proposal => proposal.id), afterReload },
      )
    },
    undo: key => undo($, key),
  }
}

/** Turns the pane to the proposals and opens it; where it cannot be shown, the answer holds them as text. */
async function showProposals($: EngineInterface): Promise<string> {
  await turnTo($, { kind: 'proposals' })
  // Opens with what the band holds and reads the proposals again behind it.
  $.clock.after(0, inBackground($, () => refresh($, true)))
  const proposals = await read($, proposalsAtom)
  return showInPane($, PROPOSALS_PLACED, () => proposalLines(proposals))
}

/**
 * `open` on the band's row: the pane opens in the view it starts in, as the person's own open, so
 * it is placed at any width, and asks again what the session was given.
 * `staysOpen` where the band is drawn under the fullscreen layout at a width that docks a pane.
 * A button has no answer to put the lines in, so where no pane can be shown the band names the
 * command that answers with them.
 */
async function openFromBand($: EngineInterface, staysOpen: boolean): Promise<void> {
  await turnToStart($)
  $.clock.after(0, inBackground($, () => refresh($, true)))
  lookLater($, 0)
  const answer = await placedOrWhyNot($, staysOpen)
  if (answer !== SESSION_PLACED) {
    await update($, noticeAtom, () => `${answer}; /${SESSION_COMMAND.name} answers with the lines`)
  }
}

/** Opens the pane for the band's row; an open Claude Code refuses is said like a pane that cannot be shown. */
async function placedOrWhyNot($: EngineInterface, staysOpen: boolean): Promise<string> {
  try {
    const [answer] = (await showInPane($, SESSION_PLACED, () => [], staysOpen)).split('\n')
    return answer ?? SESSION_PLACED
  } catch (error) {
    return `the m2b pane could not be opened: ${plainLine(String(error))}`
  }
}

function verbOf(action: BandSettle | KeepForEveryProject): string {
  return action === 'drop' ? 'drop' : 'keep'
}

/** The texts that say something, as one. */
function joined(texts: readonly string[], separator: string): string {
  return texts.filter(text => text !== '').join(separator)
}

function failed(error: string): BandSnapshot {
  return { candidates: [], review: null, error }
}

export const register: Register = on => {
  on('session.start', async ($, e, next) => {
    const result = await next(e)
    if (await isCurationRun($)) {
      return result
    }
    // A reload of the mod runs this again and cancels the old module's timers.
    minuteTimer?.cancel()
    sessionTimer?.cancel()
    for (const timer of [...undoTimers.values(), ...lockTimers.values(), ...lookTimers]) {
      timer.cancel()
    }
    undoTimers.clear()
    lockTimers.clear()
    await forgetTypedFields($)
    lookTimers.clear()
    isOpeningDue = true
    await carryPressesOver($)
    // A reload of the mod took the lines of a topic, the values of the settings, the open tasks, the
    // radar and the facts with the old module: the pane starts over.
    if (['topic', 'settings', 'tasks', 'cockpit', 'facts', 'fact', 'source'].includes((await read($, paneViewAtom))?.kind ?? '')) {
      await turnTo($, null)
    }
    loadedVersion = await readLoadedVersion($)
    askCoreAgain()
    isCockpitServed = false
    const cockpitCommand = (await isCockpitNameFree($)) ? [COCKPIT_COMMAND] : []
    for (const command of [SESSION_COMMAND, NOTE_COMMAND, REVIEW_COMMAND, SEARCH_COMMAND, PROPOSALS_COMMAND, SETTINGS_COMMAND, ...cockpitCommand]) {
      try {
        await $.command.register(command)
        isCockpitServed ||= command === COCKPIT_COMMAND
      } catch {
        // Without the command the band still runs; the skills note and search the same way.
      }
    }
    const radarOn = (await isRadarAddOn($)) || (await isRadarSweepRun($))
    const propose = radarOn ? PROPOSE_TOOL_BESIDE_THE_RADAR : PROPOSE_TOOL
    const tools = [NOTE_TOOL, SEARCH_TOOL, ...((await isHandingInOn($)) ? [propose] : []), ...(radarOn ? [RADAR_TOOL] : [])]
    let isRadarOffered = false
    for (const tool of tools) {
      try {
        await $.tool.register(tool)
        isRadarOffered ||= tool === RADAR_TOOL
      } catch {
        // Without the tool the model runs the skill's command, as where no mod runs.
      }
    }
    // What the session got, not what it was meant to get: the tab says so where the two differ.
    noteRadarTool(isRadarOffered)
    minuteTimer = $.clock.every(REFRESH_EVERY_MS, inBackground($, () => refresh($)))
    sessionTimer = $.clock.every(LOOK_EVERY_MS, inBackground($, () => lookAtState($)))
    $.clock.after(0, inBackground($, () => refresh($)))
    lookLater($, 0, true)
    void noteSeen($)
    return result
  })

  on('turn.complete', async ($, e, next) => {
    const result = await next(e)
    if (e.agentId === undefined && !(await isCurationRun($))) {
      await noteAnswer($, e.answer)
      $.clock.after(0, inBackground($, () => refresh($, true)))
      lookLater($, 0)
    }
    return result
  })

  // `/clear` and a resume end the conversation while the process goes on under a new session id,
  // and no session start follows: what the pane holds is about the conversation that ended.
  on('session.end', async ($, e, next) => {
    const result = await next(e)
    if ((e.reason === 'clear' || e.reason === 'resume') && !(await isCurationRun($))) {
      isOpeningDue = true
      // The band reads nothing that `/clear` changes, so its next drawing may be a minute away.
      if (isTerminalFullscreen) {
        openSoon($)
      }
      await forgetSession($)
      // A note half typed belongs to the conversation that ended, as what the last write said does.
      await forgetTypedFields($)
      // A topic's lines were opened from the list of the conversation that ended.
      if ((await read($, paneViewAtom))?.kind === 'topic') {
        await turnTo($, null)
      }
      lookUnderNewId($, e.sessionId, NEW_ID_TRIES)
    }
    return result
  })

  on('command.run', { command: SESSION_COMMAND.name }, async ($, e, next) => {
    if (await isCurationRun($)) {
      return next(e)
    }
    const notReady = await notSetUpLine($, 'not shown')
    if (notReady !== null) {
      return { text: notReady }
    }
    await turnToStart($)
    // Opens with what the band holds and reads it again behind the pane. What the session was
    // given is asked first: where no pane can be shown, the lines go into the conversation.
    $.clock.after(0, inBackground($, () => refresh($, true)))
    const isFresh = await lookWithin($, COMMAND_WAITS_MS)
    const model = await sessionModel($)
    // The pane draws the answer when it comes. The text is given once, so without a fresh answer
    // it says that m2b has not looked, never what an earlier look said.
    const lines = (): string[] => sessionLines(isFresh ? model : { ...model, given: null })
    // Beside the chat the start view stays; above the prompt it is a dialog that Escape closes.
    return { text: await showInPane($, SESSION_PLACED, lines, docksFor(e.presentation)) }
  })

  on('command.run', { command: NOTE_COMMAND.name }, async ($, e, next) => {
    // Registered only outside a curation run, where nothing would type it; the band stays out of it.
    if (await isCurationRun($)) {
      return next(e)
    }
    const outcome = await note($, e.args, () => isSetUp($))
    if (outcome.isWritten) {
      await countNote($)
      // The status line counts the new capture without waiting for the minute.
      $.clock.after(0, inBackground($, () => refresh($, true)))
    }
    return { text: outcome.line }
  })

  // A run fires for whichever command bears the name: one of the person's own or another plugin's,
  // which m2b left the name to, runs on as theirs. Nothing in a curation run, which no one types in.
  on('command.run', { command: COCKPIT_COMMAND.name }, async ($, e, next) => {
    if (!isCockpitServed || (await isCurationRun($))) {
      return next(e)
    }
    return { text: cockpitCommandText(await goToCockpit($, 'command'), e.args) }
  })

  on('command.run', { command: REVIEW_COMMAND.name }, async ($, e, next) => {
    if (await isCurationRun($)) {
      return next(e)
    }
    const notReady = await notSetUpLine($, 'not shown')
    if (notReady !== null) {
      return { text: notReady }
    }
    await turnTo($, { kind: 'review' })
    // Opens with what the band holds and reads the run again behind it.
    $.clock.after(0, inBackground($, () => refresh($, true)))
    const [snapshot, run] = [await read($, snapshotAtom), await read($, runAtom)]
    const nowMs = await $.clock.now()
    const text = await showInPane($, 'the last curation run is in the m2b pane', () => reviewLines(snapshot, run, nowMs))
    return { text }
  })

  on('command.run', { command: PROPOSALS_COMMAND.name }, async ($, e, next) => {
    if (await isCurationRun($)) {
      return next(e)
    }
    const notReady = await notSetUpLine($, 'not shown')
    return { text: notReady ?? (await showProposals($)) }
  })

  // The command opens the view and no more: it takes no value, whoever ran it and whatever
  // follows its name. Its answer is one line without a value, because an answer reaches the model.
  on('command.run', { command: SETTINGS_COMMAND.name }, async ($, e, next) => {
    if (await isCurationRun($)) {
      return next(e)
    }
    const notReady = await notSetUpLine($, 'not shown')
    if (notReady !== null) {
      return { text: notReady }
    }
    const press = await newPressToken($)
    beginSettings(press, await thisFolderOf($))
    await turnTo($, { kind: 'settings', press, aside: null, drawn: 0 })
    const [answer] = (await showInPane($, SETTINGS_PLACED, () => [])).split('\n')
    if (answer !== SETTINGS_PLACED) {
      // No pane: nothing is read, and the list is where a terminal shows it.
      return { text: `${answer}; ${SETTINGS_IN_A_TERMINAL}` }
    }
    $.clock.after(0, inBackground($, () => loadSettings($, press)))
    return { text: SETTINGS_PLACED }
  })

  on('command.run', { command: SEARCH_COMMAND.name }, async ($, e, next) => {
    if (await isCurationRun($)) {
      return next(e)
    }
    const request = searchRequest(e.args)
    if (plainLine(request.text).trim() === '') {
      return { text: `nothing searched: write what to look for after the command, as in /${SEARCH_COMMAND.name} plywood` }
    }
    const notReady = await notSetUpLine($, 'not searched')
    if (notReady !== null) {
      return { text: notReady }
    }
    const outcome = await searchStore($, request.text, request.wholeWords)
    if ('line' in outcome) {
      return { text: outcome.line }
    }
    const { search } = outcome
    const summary = searchSummary(search)
    if (search.total === 0) {
      return { text: summary }
    }
    await turnTo($, { kind: 'search', search })
    return { text: await showInPane($, searchPlaced(search), () => [summary, ...searchLines(search)]) }
  })

  // Registered only outside a curation run; a call there is not this mod's to answer. The tools are
  // served at `tool.run`, which comes after Claude Code's permission check: a call the check refuses
  // reaches no command, and one it asks about runs only once the person said yes in the dialog. A
  // tool answered at `tool.call` runs ahead of that check, unasked.
  on('tool.run', { tool: NOTE_TOOL_NAME }, async ($, e, next) => {
    if (await isCurationRun($)) {
      return next(e)
    }
    const notReady = await notSetUpLine($, 'not noted')
    const answer = notReady === null ? await noteTool($, e) : { error: notReady }
    if ('error' in answer) {
      return { deny: answer.error }
    }
    await countNote($)
    // The status line counts the new capture without waiting for the minute.
    $.clock.after(0, inBackground($, () => refresh($, true)))
    return { result: answer.text }
  })

  on('tool.run', { tool: SEARCH_TOOL_NAME }, async ($, e, next) => {
    if (await isCurationRun($)) {
      return next(e)
    }
    const notReady = await notSetUpLine($, 'could not search')
    const answer = notReady === null ? await searchTool($, e) : { error: notReady }
    return 'error' in answer ? { deny: answer.error } : { result: answer.text }
  })

  // Offered only where the owner turned handing in on. A session that started before they turned
  // it off still has the tool, and the command refuses.
  on('tool.run', { tool: PROPOSE_TOOL_NAME }, async ($, e, next) => {
    if (await isCurationRun($)) {
      return next(e)
    }
    const refusal = e.agentId === undefined ? await notSetUpLine($, NOT_HANDED_IN) : ONLY_THE_MAIN_CONVERSATION
    const answer = refusal === null ? await proposeTool($, e) : { error: refusal }
    return 'error' in answer ? { deny: answer.error } : { result: answer.text }
  })

  on('tool.check', { tool: NOTE_TOOL_NAME }, async ($, e, next) => {
    const verdict = await next(e)
    const isOwn = isInOwnWords(noteTextOf(e.input), await read($, ownPromptsAtom))
    return verdictFor($, e, verdict, NOTE_COMMAND_LINE, isOwn)
  })
  on('tool.check', { tool: SEARCH_TOOL_NAME }, async ($, e, next) =>
    verdictFor($, e, await next(e), searchCommandLineOf(e.input)),
  )
  on('tool.check', { tool: PROPOSE_TOOL_NAME }, async ($, e, next) =>
    verdictFor($, e, await next(e), PROPOSE_COMMAND_LINE),
  )

  // Offered only where the owner turned `radar.add` on. A session that started before they turned
  // it off still has the tool, and the command refuses. Served at `tool.run` as the tools above: a
  // call with the person's yes runs only once they said it in the dialog `tool.check` asks for.
  on('tool.run', { tool: RADAR_TOOL_NAME }, async ($, e, next) => {
    if (await isCurationRun($)) {
      return next(e)
    }
    const refusal =
      e.agentId === undefined ? await notSetUpLine($, NOT_DONE_ON_THE_RADAR) : ONLY_THE_MAIN_CONVERSATION_ADDS
    const answer = refusal === null ? await radarTool($, e) : { error: refusal }
    return 'error' in answer ? { deny: answer.error } : { result: answer.text }
  })
  on('tool.check', { tool: RADAR_TOOL_NAME }, async ($, e, next) => radarVerdictFor($, e, await next(e)))

  // The person's close on the review, a search or the proposals leads back to the view the pane
  // starts in: answered here without `next`, the pane stays open. On the start view it closes, and
  // beside the chat that is kept, so the pane does not open by itself until they open it again.
  // When this throws, the pane closes as it was asked to: a pane that cannot be closed is worse
  // than one that closes a view too early. The mod's own close is not this hook's: Claude Code
  // leaves a plugin's hooks out of a close its own code made, and `showInPane` sees to it.
  on('ui.close', { id: PANE_ID }, async ($, e, next) => {
    if (e.origin.kind === 'plugin') {
      // Another plugin's close: the pane starts in its start view when it opens next, a topic's
      // lines and the settings' values go, and a press that still waits is taken back, since
      // nobody could do that any more.
      dropWaitingChange()
      await turnTo($, null)
      return next(e)
    }
    const nowMs = await $.clock.now()
    const view = await read($, paneViewAtom)
    const isOnStartView = await isStartView($, view)
    const isRightAfterBack = wentBackAtMs !== null && nowMs - wentBackAtMs < SAME_KEY_TWICE_MS
    const answer = closeAnswer(e.origin.kind, isOnStartView, staysBesideChat(paneSeats.values()), isRightAfterBack)
    if (answer === 'back') {
      if (!isOnStartView) {
        wentBackAtMs = nowMs
      }
      // Not awaited: the way back opens the pane anew, and from inside the pane's own close that
      // open could wait for this hook to end.
      $.clock.after(0, () => {
        backToStart($).catch(() => undefined)
      })
      return { value: undefined }
    }
    if (answer === 'by hand') {
      try {
        await $.store.set(CLOSED_BY_HAND, true)
      } catch {
        // The pane closes all the same; it then opens by itself again in the next session.
      }
    }
    // Whoever closes it, the pane starts in its start view when it opens next.
    await turnTo($, null)
    const result = await next(e)
    // Once the close has settled, the seats go. Not awaited:
    // asked from inside the pane's own close, Claude Code may still list the pane.
    $.clock.after(0, () => {
      seatsAfterClose($).catch(() => undefined)
    })
    return result
  }).catch(async ($, e, next) => {
    // The pane closes without its view being turned: a topic's lines, the settings' values and the
    // tasks and the radar go all the same, and so do the seats, which the pane's next drawing notes anew.
    forgetTopicUnless(null)
    forgetSettingsUnless(null)
    forgetTasksUnless(null)
    for (const key of TAB_PRESS_KEYS) {
      await takeBack($, key)
    }
    forgetRadarUnless(null)
    await takeBackLessonDrops($)
    forgetLessonsUnless(null)
    forgetFactsUnless(null)
    forgetSourceUnless(null)
    paneSeats.clear()
    return next(e)
  })

  on('ui.render', { component: 'Pane', requestId: PANE_ID }, async ($, e) => {
    paneSeats.set(e.surface, e.props.placement)
    // The small form of the desktop app is read at a glance, whatever view the pane was turned to.
    if (e.props.placement === 'widget') {
      return glancePane($, e, await sessionModel($))
    }
    const view = await read($, paneViewAtom)
    const proposals = await read($, proposalsAtom)
    const ui = $.ui.resolve(e)
    const { Box } = ui
    return (
      <Box flexDirection="column">
        <Box marginBottom={1}>{tabRow(ui, paneTabs(view, proposals?.waiting.length ?? 0, to => turnByTab($, to), { toFactFile: from => backToFactFile($, from), toTopic: fact => backToTopic($, fact), readFactFileAgain: () => readFactFileByItsTab($) }))}</Box>
        {await viewOfPane($, e, view, proposals, e.props.bodyColumns)}
      </Box>
    )
  })

  // The band clears its notice here and keeps the words of the person's own prompt for the note
  // tool; when that throws or overruns, the prompt still enters as typed, through the catch instead
  // of an engine report naming m2b as the failed hook. A prompt not kept only makes a note ask.
  on('prompt.submit', async ($, e, next) => {
    await update($, noticeAtom, () => null)
    await update($, rowNoticeAtom, () => null)
    await update($, proposalsNoticeAtom, () => null)
    await update($, sessionNoticeAtom, () => null)
    await forgetCurateNotice($)
    if (isOwnPrompt(e)) {
      await update($, ownPromptsAtom, prompts => withPrompt(prompts ?? [], e.text))
    }
    lookLater($, LOOK_AFTER_GIVING_MS)
    return next(e)
  }).catch(($, e, next) => next(e))

  on('ui.render', { component: 'AbovePrompt' }, async ($, e, next) => {
    // A session start says nothing of the layout; every drawing does. So the pane opens by itself
    // with the band's first drawing on a terminal under the fullscreen layout, where it sits beside
    // the chat. On the main screen it would be a block above the prompt in every session, and never
    // opens unasked. Another surface's drawing opens nothing: the pane is one for the session, and
    // a terminal on the main screen would seat it above the prompt.
    if (e.surface === 'terminal' && e.viewport?.isFullscreen === true) {
      isTerminalFullscreen = true
      if (isOpeningDue) {
        openSoon($)
      }
    }
    if (e.props.hasSurvey) {
      return next(e)
    }
    const model = await bandModel($)
    const line = standsBelow(model, e.surface) ? null : bandLine(model, e.surface)
    if (line === null) {
      return next(e)
    }
    const staysOpen = docksFor({ isFullscreen: e.viewport?.isFullscreen === true, columns: e.viewport?.columns ?? 0 })
    return bandRow($, e, line, () => openFromBand($, staysOpen))
  })

  // With the band below the prompt, the hint line there ends in it: as a row m2b draws after the
  // engine's text where the line has room for it, else as words the engine adds to its own line.
  on('ui.render', { component: 'PromptHint' }, async ($, e, next) => {
    const model = await bandModel($)
    const line = standsBelow(model, e.surface) ? bandLine(model, e.surface) : null
    if (line === null) {
      return next(e)
    }
    // What another plugin added to the line stays: before m2b's words, and in the row as the engine's text.
    const added = e.props.tail ?? ''
    const below = belowPrompt(line, joined([e.props.hint, added], ' '), e.viewport?.columns ?? null, SESSION_COMMAND.name)
    if (below.kind === 'tail') {
      return next({ ...e, props: { ...e.props, tail: joined([added, below.text], ' · ') } })
    }
    // On a terminal a click presses a button below the prompt under the fullscreen layout alone.
    const isFullscreen = e.viewport?.isFullscreen === true
    const staysOpen = docksFor({ isFullscreen, columns: e.viewport?.columns ?? 0 })
    const onOpen = isFullscreen ? () => openFromBand($, staysOpen) : null
    return hintRow($, e, joined([e.props.hint, added], ' '), below.line, onOpen, SESSION_COMMAND.name)
  }).catch(($, e, next) => next(e))
}
