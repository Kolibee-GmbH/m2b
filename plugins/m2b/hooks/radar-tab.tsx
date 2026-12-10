import type { ElementTable, EngineInterface, RenderChildren, ResolveInput } from 'claude-code'

import type { BandPress, PaneView, RadarPending } from '../types'
import { button, part, pressLine, said, styleOf, under } from './look'
import type { ButtonSpec, PartSpec, Tone } from './look'
import { m2bHome, runM2b } from './m2b'
import { dayInWords, ownersOffsetAt } from './moment'
import { plainLine, withoutHidden } from './plain-text'
import { undoKey } from './rows'
import { pressTurnsSessionSwitchOn } from './settings'
import { isRadarAddOn, isRadarSweepDaily } from './tools'
import type { CockpitPlace, Folder } from './tools'
import type { Gone } from './cockpit'

/*
 * The tab "Cockpit", which draws the radar: the day, the sources, and what the owner promised, what
 * waits on him and what he waits on, as `m2b radar --json --day` answers at the moment the tab is
 * turned to, the last three in three parts. An entry has `close` after
 * it, which opens the field `outcome`; Enter there closes the entry with those words after the
 * undo window, as the owner's own press (`m2b radar close`). A session that waits and a pull request
 * are listed where they belong and close nothing: they are no entries, and what ends them is the
 * session or the pull request's host; in herdr a session that waits has `go`, which focuses the pane it runs in. What a sweep found and could not file waits in a part of its own, with `keep`,
 * which files it as a confirmed entry, and `drop` (`m2b radar pending`), each after the undo window
 * as the owner's own press; one kept for a credential near it says only where and when, with `drop`.
 * Each source of the owner's list stands in a part of its own with how far it was read, and below it
 * each window a reading could not read; the sources not read name only the built-in ones after it.
 *
 * Who and what are this module's alone, for the opening that read them, and dropped the moment the
 * pane turns away, as the titles of the tab `Tasks` are: the session's state is one every plugin can
 * read. An entry's id is a hash of its kind and words, so a press may stand under it there.
 */

/**
 * One row of a list: an entry, which `close` ends, or a session or pull request, which only says.
 * Each is drawn as its title and, below it in the quiet color, where it comes from: an entry's
 * day, topic and source; a session's or pull request's `origin`, then its topic.
 */
export type RadarRow =
  | { kind: 'entry'; id: string; who: string; text: string; when: string | null; topic: string | null; source: string | null }
  | {
      kind: 'said'
      group: SaidGroup
      key: string
      title: string
      origin: string[]
      topic: string | null
      href: string | null
      // A pull request nobody touched for 30 days: counted in one line, not drawn as a row.
      isOlder: boolean
      // A session that waits, with the herdr pane it runs in; null for a pull request and a session outside herdr.
      goTo: { session: string; pane: string } | null
    }

/** What a row that only says is: they stand after a list's entries, each group under its own line. */
type SaidGroup = 'sessions' | 'pulls'

const GROUPS: readonly { group: SaidGroup; title: string }[] = [
  { group: 'sessions', title: 'Sessions' },
  { group: 'pulls', title: 'Pull requests' },
]

export type RadarList = 'promise' | 'ask' | 'wait'

/**
 * An item a sweep could not file: who and what, where and when it was written, its words and why it
 * waits. Who, what and the words are null for one kept for a credential near it.
 */
export type PendingRow = { id: string; who: string | null; text: string | null; where: string; words: string | null; why: string }

/**
 * A source of the owner's list as its row says it: its name and how far it stands, what the last
 * reading failed on, and each window not read, each a line. `tone` is the color of the first line:
 * quiet for a source turned off, trouble for one refused. `isSwept`: a sweep reads it, neither off nor refused.
 * `toolsMissing`: m2b's sentence that the source names no tools and a sweep on its own reads only files,
 * said below what the last reading failed on, which names the tool Claude Code refused.
 */
export type SourceRow = {
  slug: string
  line: string
  tone: 'plain' | 'quiet' | 'trouble'
  isSwept: boolean
  failed: string | null
  toolsMissing: string | null
  gaps: string[]
}

/**
 * A line of the day: an event, a task due or a follow-up due, with its label in a column of its own
 * (`09:00-10:00`, `all day`, `overdue`, `due today`, `follow up`) and its tone; or a line that says
 * what could not be read there.
 */
export type DayLine = { kind: 'item'; key: string; label: string; tone: Tone; text: string } | { kind: 'said'; key: string; text: string }

/** The day as `m2b radar --json --day` gives it: its lines, none where nothing is due and nothing failed. */
export type DayLook = { lines: DayLine[] }

/**
 * How the sweep on this machine stands, as the core says it: whether one runs now, and how the last
 * one ended (`done`, `behind` with sources left to read, `failed`) and why.
 */
export type SweepLook = { isRunning: boolean; ended: string | null; reason: string | null }

export type RadarLook =
  | { state: 'reading' }
  | {
      state: 'read'
      lists: Record<RadarList, RadarRow[]>
      pending: PendingRow[]
      sources: SourceRow[]
      // Null where the answer holds no day: a core from before the Cockpit.
      day: DayLook | null
      // Null where the answer says nothing of a sweep: a core from before the Cockpit.
      sweep: SweepLook | null
      // When the answer drawn was read, in words, where it is the one the core kept last; null for a fresh read.
      asOf: string | null
      // Why the fresh read failed while the kept answer stands; null while it reads, and for a fresh read.
      readFailed: string | null
      notRead: string[]
      isAddOn: boolean
      hasSources: boolean
      isSweepDaily: boolean
    }
  | { state: 'failed'; error: string }

/** What the tab draws from this machine's switches rather than from the core's answer. */
export type MachineSide = { isAddOn: boolean; isSweepDaily: boolean }

const NO_MACHINE_SIDE: MachineSide = { isAddOn: true, isSweepDaily: false }

async function machineSide($: EngineInterface): Promise<MachineSide> {
  const [isAddOn, isSweepDaily] = await Promise.all([isRadarAddOn($), isRadarSweepDaily($)])
  return { isAddOn, isSweepDaily }
}

const NO_COCKPIT: CockpitPlace = { folder: null, isInHerdr: false, pane: null, here: null }

const LISTS: readonly { list: RadarList; title: string }[] = [
  { list: 'promise', title: 'You promised' },
  { list: 'ask', title: 'Waits on you' },
  { list: 'wait', title: 'You wait on' },
]

/** The entry whose row `close` opened, with the words as they stand in its field. */
type Closing = { id: string; draft: string }

/** What a press on a row that waits or writes does, in words, and the line the row shows below it. */
type Doing = { words: string; line: string }

let held: { press: string; look: RadarLook } | null = null
const refusals = new Map<string, string>()
let closing: Closing | null = null
const doing = new Map<string, Doing>()
// Whether this session was offered the radar tool when it started: the mod offers it only then, so a
// `radar.add` turned on later holds for the sessions that start after it. Null until the start said.
let toolOffered: boolean | null = null

/** Notes whether the session start offered the radar tool, each time it registers the tools. */
export function noteRadarTool(offered: boolean): void {
  toolOffered = offered
}

// What the last press on `on`, `daily` or `set up sources` came to, said below its line until the next press there.
let turnOnRefusal: string | null = null
let sweepRefusal: string | null = null
// What `m2b config set` refused on the last press on `this folder`, said below it.
let folderRefusal: string | null = null
let lastSourcesAsk: PromptFillOutcome | null = null
// What the core refused on the last press on `sweep`; and, where a sweep was started from this
// opening, the number of the last read begun before it, until a read begun after it says how it stands.
let sweepStartRefusal: string | null = null
let sweepStartedAfterRead: number | null = null
// How many reads of the radar this module was told of: a read that began before a start says nothing of it.
let readsBegun = 0
// The opening whose `go` is jumping now, one press at a time; and what came of its last jump, said below `go`.
let goingFor: string | null = null
let lastGone: Gone | null = null
// Where the Cockpit is, for the opening held: read once as the tab is turned to, and drawn apart
// from the radar's answer, since the jump needs no radar: it stands while the radar is read or failed.
let cockpit: CockpitPlace = NO_COCKPIT
// This session's id, read as the tab is turned to: its own row has no `go`, the pane is the one in view.
let ownSession: string | null = null
// The waiting session whose `go` is jumping now, one press at a time in the tab; and what came of the
// last jump to a session, said below that session's row.
let goingToSession: string | null = null
let lastGoneToSession: { session: string; gone: Gone } | null = null
// What became of the last press on `ask`, said below that entry until the next press on one.
let lastAsk: { id: string; asked: PromptFillOutcome } | null = null

/** The number of a read of the radar about to begin, for `fillRadar` to tell reads begun before a start from those after it. */
export function beginRead(): number {
  readsBegun += 1
  return readsBegun
}

export function beginRadar(press: string, place: CockpitPlace = NO_COCKPIT, session: string | null = null): void {
  held = { press, look: { state: 'reading' } }
  cockpit = place
  ownSession = session
  refusals.clear()
  closing = null
  doing.clear()
  turnOnRefusal = null
  sweepRefusal = null
  folderRefusal = null
  lastSourcesAsk = null
  sweepStartRefusal = null
  sweepStartedAfterRead = null
  goingFor = null
  lastGone = null
  goingToSession = null
  lastGoneToSession = null
  lastAsk = null
}

/** The session's folder the tab drew beside `this folder` for the opening `press` names, which a press writes; null where it drew none. */
export function drawnHere(press: string): Folder | null {
  return held !== null && held.press === press ? cockpit.here : null
}

/** Puts where the Cockpit is now in place for the opening `press` names, as read again after `this folder` set it. */
export function placeCockpit(press: string, place: CockpitPlace): void {
  if (held !== null && held.press === press) {
    cockpit = place
  }
}

/**
 * Puts m2b's answer in place for the press that asked; false, and nothing kept, once the pane turned
 * away. A fresh read begun after a sweep was started says how it stands, so the start noted is no
 * longer needed; one begun before it does not know of it. `read` is the number `beginRead` gave.
 */
export function fillRadar(press: string, look: RadarLook, read?: number): boolean {
  if (held === null || held.press !== press) {
    return false
  }
  const isAfterStart = sweepStartedAfterRead !== null && read !== undefined && read > sweepStartedAfterRead
  if (look.state === 'read' && look.asOf === null && look.readFailed === null && isAfterStart) {
    sweepStartedAfterRead = null
  }
  held = { press, look }
  return true
}

/** Whether the tab is still turned to the opening `press` names, so a read for it is still wanted. */
export function isRadarOpen(press: string): boolean {
  return held !== null && held.press === press
}

export function heldRadar(press: string): RadarLook {
  return held !== null && held.press === press ? held.look : { state: 'reading' }
}

/** Whether anything is kept at all. Nothing outside the module can read what it keeps, so its tests ask this. */
export function holdsRadar(): boolean {
  return (
    held !== null ||
    refusals.size > 0 ||
    closing !== null ||
    doing.size > 0 ||
    turnOnRefusal !== null ||
    sweepRefusal !== null ||
    folderRefusal !== null ||
    lastSourcesAsk !== null ||
    sweepStartRefusal !== null ||
    sweepStartedAfterRead !== null ||
    goingFor !== null ||
    lastGone !== null ||
    cockpit.folder !== null ||
    ownSession !== null ||
    goingToSession !== null ||
    lastGoneToSession !== null ||
    lastAsk !== null
  )
}

export function forgetRadarUnless(view: PaneView | null): void {
  if (held !== null && !(view !== null && view.kind === 'cockpit' && view.press === held.press)) {
    held = null
    refusals.clear()
    closing = null
    doing.clear()
    turnOnRefusal = null
    sweepRefusal = null
    folderRefusal = null
    lastSourcesAsk = null
    sweepStartRefusal = null
    sweepStartedAfterRead = null
    goingFor = null
    lastGone = null
    cockpit = NO_COCKPIT
    ownSession = null
    goingToSession = null
    lastGoneToSession = null
    lastAsk = null
  }
}

/** Notes what `m2b settings set radar.add true` refused on a press on `on`, or clears it, for the opening `opening` names alone. */
export function noteTurnOnRefusal(opening: string, reason: string | null): void {
  if (held !== null && held.press === opening) {
    turnOnRefusal = reason
  }
}

/** Notes what `m2b settings set radar.sweep daily` refused on a press on `daily`, or clears it, for the opening `opening` names alone. */
export function noteSweepRefusal(opening: string, reason: string | null): void {
  if (held !== null && held.press === opening) {
    sweepRefusal = reason
  }
}

/** Notes what `m2b config set` refused on a press on `this folder`, or clears it, for the opening `opening` names alone. */
export function noteFolderRefusal(opening: string, reason: string | null): void {
  if (held !== null && held.press === opening) {
    folderRefusal = reason
  }
}

/** Notes what `m2b radar sweep --detach` refused on a press on `sweep`, or clears it, for the opening `opening` names alone. */
export function noteSweepStartRefusal(opening: string, reason: string | null): void {
  if (held !== null && held.press === opening) {
    sweepStartRefusal = reason
  }
}

/**
 * Begins a jump from `go` for the opening `opening` names: false, and nothing begun, where the tab
 * turned away or a jump from it runs still. One press at a time: a second while herdr starts Claude
 * would only be told that the first is at it.
 */
export function beginGo(opening: string): boolean {
  if (held === null || held.press !== opening || goingFor === opening) {
    return false
  }
  goingFor = opening
  lastGone = null
  return true
}

/** Notes what came of the jump `beginGo` began, for the opening `opening` names alone. */
export function noteGone(opening: string, gone: Gone): void {
  if (held !== null && held.press === opening && goingFor === opening) {
    goingFor = null
    lastGone = gone
  }
}

/**
 * Begins a jump from a waiting session's `go`: false, and nothing begun, where the tab turned away
 * or a jump to a session runs still, one press at a time as for the Cockpit's `go`.
 */
export function beginGoToSession(opening: string, session: string): boolean {
  if (held === null || held.press !== opening || goingToSession !== null) {
    return false
  }
  goingToSession = session
  lastGoneToSession = null
  return true
}

/** Notes what came of the jump `beginGoToSession` began, for the opening `opening` names alone. */
export function noteGoneToSession(opening: string, session: string, gone: Gone): void {
  if (held !== null && held.press === opening && goingToSession === session) {
    goingToSession = null
    lastGoneToSession = { session, gone }
  }
}

/** Notes that a press on `sweep` started one, so the part says `sweeping` until a fresh read says how it stands. */
export function noteSweepStarted(opening: string): void {
  if (held !== null && held.press === opening) {
    sweepStartedAfterRead = readsBegun
  }
}

/**
 * Whether the part says `sweeping`: a fresh read says one runs, or one was just started from this
 * opening. The kept answer's word on it is no news: a sweep it saw may have ended long since.
 */
export function isSweeping(look: Extract<RadarLook, { state: 'read' }>): boolean {
  return (look.asOf === null && look.sweep?.isRunning === true) || sweepStartedAfterRead !== null
}

/** Notes what became of a press on `ask` on the entry `id`, said below it, for the opening `opening` names alone. */
export function noteEntryAsked(opening: string, id: string, asked: PromptFillOutcome): void {
  if (held !== null && held.press === opening) {
    lastAsk = { id, asked }
  }
}

/** Notes what became of a press on `set up sources`, said below its line, for the opening `opening` names alone. */
export function noteSourcesAsked(opening: string, asked: PromptFillOutcome): void {
  if (held !== null && held.press === opening) {
    lastSourcesAsk = asked
  }
}

/** `close` on a row: its field opens empty; any other row's field closes. */
export function openClosing(opening: string, id: string): void {
  if (held !== null && held.press === opening) {
    closing = { id, draft: '' }
  }
}

/** `cancel`, and a close written: the field of the entry `id` closes. */
export function cancelClosing(id: string): void {
  if (closing?.id === id) {
    closing = null
  }
}

/** Every change of the text in the open field, kept so it is drawn again and given back after undo. */
export function typedOutcome(id: string, value: string): void {
  if (closing?.id === id) {
    closing.draft = value
  }
}

/**
 * Enter in the field of the entry `id`: the outcome to write, one line, or null for a text of
 * blanks alone, which writes nothing. The text stays in the field, so undo and a refusal find it.
 */
export function takeOutcome(id: string, value: string): string | null {
  if (closing?.id !== id) {
    return null
  }
  closing.draft = value
  const line = plainLine(value).trim()
  return line === '' ? null : line
}

/** What a press on the row of the entry `id` does while it waits and writes; null once it is over. */
export function noteDoing(id: string, what: Doing | null): void {
  if (what === null) {
    doing.delete(id)
  } else {
    doing.set(id, what)
  }
}

/** Notes what `m2b radar close` refused on a row, or clears it, for the opening `opening` names alone. */
export function noteRefusal(opening: string, id: string, reason: string | null): void {
  if (held === null || held.press !== opening) {
    return
  }
  if (reason === null) {
    refusals.delete(id)
  } else {
    refusals.set(id, reason)
  }
}

/** Notes what `m2b radar pending keep` or `drop` refused on the item `id`, for the opening `opening` names alone. */
export function notePendingRefusal(opening: string, id: string, verb: RadarPending, reason: string | null): void {
  noteRefusal(opening, pendingKey(id), reason === null ? null : `${verb} it: ${reason}`)
}

/** What the presses, the line a press writes and a refusal of the item `id` are held under. */
export function pendingKey(id: string): string {
  return `pending:${id}`
}

/** The key under which the presses hold a press on the entry `id`: its id names no person. */
export function radarPressKey(id: string): string {
  return `radar:${id}`
}

// As long as the band waits: the answer holds the task list and the calendar too, each within a budget of its own.
const READ_TIMEOUT_MS = 90_000
// As much of a waiting session's question as the core's own line shows: its end, where the question is.
const QUESTION_SHOWN = 120
const OTHER_SHAPE = 'm2b answered something other than the radar'
const READING = 'm2b is reading the radar…'
const NOTHING_OPEN = 'Nothing open on the radar.'
// The one part where no list can be named; a part never bears the name of its tab.
const OPEN = 'Open'
const NOT_READ = 'Not read'
const PENDING_TITLE = 'A sweep asks you'
const SOURCES_TITLE = 'Sources'
const TODAY_TITLE = 'Today'
// The labels of the day stand in one column, as wide as the widest: a time span.
const DAY_COLUMN = '00:00-00:00'.length

/** Reads the radar as the store holds it now, and whether sessions add to it; whatever fails, the look says why. */
/**
 * Reads the radar for the tab. `isOpening`: the first read of an opening, which the core counts as the
 * tab opened (`--opened`) for `m2b status`; the reads that follow while the tab stays count nothing.
 */
export async function readRadar($: EngineInterface, isOpening = false): Promise<RadarLook> {
  const args = ['radar', '--json', '--day', ...(isOpening ? ['--opened'] : [])]
  const [outcome, machine] = await Promise.all([runM2b($, args, READ_TIMEOUT_MS), machineSide($)])
  if (!outcome.ok) {
    return { state: 'failed', error: outcome.error }
  }
  return outcome.isCut ? { state: 'failed', error: 'the radar was too long to read' } : parseRadar(outcome.stdout, machine)
}

// Where the core keeps its last answer of `m2b radar --json --day`, in the machine's state folder.
const KEPT_FILE = '.local/state/m2b/radar-day.json'

/**
 * The answer the core kept last, as the tab draws it while its own read runs, with when it was read;
 * null where there is none, or none of the shape the tab draws. The core writes the file for the
 * owner alone and the mod only reads it: who and what stay on this machine and in this module.
 */
export async function readKeptRadar($: EngineInterface): Promise<RadarLook | null> {
  const home = await m2bHome($)
  if (home === undefined) {
    return null
  }
  let kept: unknown
  try {
    kept = JSON.parse(await $.fs.read(`${home}/${KEPT_FILE}`))
  } catch {
    return null
  }
  const written = isFields(kept) ? text(kept['written']) : null
  const writtenMs = written === null ? Number.NaN : Date.parse(written)
  if (!isFields(kept) || !isFields(kept['answer']) || Number.isNaN(writtenMs)) {
    return null
  }
  const [machine, nowMs] = await Promise.all([machineSide($), $.clock.now()])
  const look = parseRadar(JSON.stringify(kept['answer']), machine)
  return look.state === 'read' ? { ...look, asOf: clockWords(writtenMs, nowMs) } : null
}

/**
 * What the tab shows when a read failed: what it drew stays, with why, so the owner keeps what he saw
 * (the kept answer with its time, or the last fresh read, as while a sweep is followed); with
 * nothing drawn yet, that the radar could not be read.
 */
export function failedOver(shown: RadarLook, error: string): RadarLook {
  return shown.state === 'read' ? { ...shown, readFailed: error } : { state: 'failed', error }
}

/** A moment as the owner's clock says it: `09:12` on today's date, `13 Mar 09:12` before. */
function clockWords(ms: number, nowMs: number): string {
  const [at, now] = [ms, nowMs].map(moment => new Date(moment + ownersOffsetAt(moment) * 60_000).toISOString())
  const [day, time] = [at?.slice(0, 10) ?? '', at?.slice(11, 16) ?? '']
  return day === now?.slice(0, 10) ? time : `${dayInWords(day, nowMs)} ${time}`
}

/** How the sweep stands in the answer, or null where it has another shape. */
function sweepOf(value: unknown): SweepLook | null {
  if (!isFields(value) || typeof value['running'] !== 'boolean') {
    return null
  }
  return { isRunning: value['running'], ended: text(value['state']), reason: text(value['reason']) }
}

// How the core names, among the sources not read, a list of sources that names none.
const SOURCES = 'sources'
// What the core names among the sources not read for the built-in ones; a source of the list of the
// same name does not hide them.
const BUILT_IN_NOT_READ: readonly string[] = ['github', 'bitbucket', 'sessions']
// The source of a pull request that names none: an answer kept before a second source came.
const GITHUB = 'github'
const NOT_SET_UP = 'not set up'

type Fields = Record<string, unknown>

function isFields(value: unknown): value is Fields {
  return typeof value === 'object' && value !== null && !Array.isArray(value)
}

function text(value: unknown): string | null {
  return typeof value === 'string' ? value : null
}

/** An entry of the answer as a row; null for one of another shape. */
function entryOf(value: unknown, topic: string | null): RadarRow | null {
  if (!isFields(value)) {
    return null
  }
  const [id, who, what] = [text(value['id']), text(value['who']), text(value['text'])]
  if (id === null || who === null || what === null) {
    return null
  }
  const due = text(value['due'])
  const followUp = text(value['follow_up'])
  const when = due !== null ? `due ${due}` : followUp !== null ? `follow up ${followUp}` : null
  return { kind: 'entry', id, who, text: what, when, topic, source: text(value['source']) }
}

/**
 * A waiting session as the row the list shows: its folder's name and what it waits on, or what it
 * asked; and the herdr pane it runs in, where the core names one, for `go`.
 */
function sessionOf(value: unknown, topic: string | null): RadarRow | null {
  if (!isFields(value) || text(value['session']) === null) {
    return null
  }
  const session = text(value['session']) ?? ''
  const folder = text(value['folder'])
  const place = folder === null ? 'a session' : (folder.split('/').filter(Boolean).at(-1) ?? 'a session')
  const question = text(value['question'])
  const waitingFor = text(value['waiting_for'])
  const what = question !== null ? `asked "${plainLine(question).slice(-QUESTION_SHOWN)}"` : `waits${waitingFor === null ? '' : ` on ${waitingFor}`}`
  const pane = text(value['pane'])
  return {
    kind: 'said',
    group: 'sessions',
    key: `session:${session}`,
    title: `${place}: ${what}`,
    origin: [],
    topic,
    href: null,
    isOlder: false,
    goTo: pane === null ? null : { session, pane },
  }
}

// The one kind of address a pull request's title links to: what gh gives, and a Bitbucket Data Center
// at its https address. Any other scheme a
// terminal would open as it stands, so it is drawn as no link.
const LINKED_SCHEME = 'https://'

/** The address a title links to, or null for one that is no `https:` address. */
function linkOf(url: string | null): string | null {
  return url !== null && url.startsWith(LINKED_SCHEME) && url.length > LINKED_SCHEME.length ? url : null
}

/**
 * A pull request as the row the list shows: its title, a link to it, and below it the repository
 * without its owner and the number, whether it is a draft, and who asks for the review. The list it
 * stands in says whether it waits on the owner's review or is his own, so the row does not.
 */
function pullOf(value: unknown, topic: string | null, waitsOnReview: boolean): RadarRow | null {
  if (!isFields(value)) {
    return null
  }
  const [repository, title, number] = [text(value['repository']), text(value['title']), value['number']]
  if (repository === null || title === null || typeof number !== 'number') {
    return null
  }
  const author = text(value['author'])
  const reviewers = value['reviewers']
  const origin = [
    `${repository.split('/').at(-1) ?? repository}#${number}`,
    ...(value['draft'] === true ? ['draft'] : []),
    ...(waitsOnReview && author !== null ? [`by ${author}`] : []),
    // A review asked of several waits on the person less than one asked of them alone.
    ...(waitsOnReview && typeof reviewers === 'number' && reviewers > 1 ? [`${reviewers} reviewers`] : []),
  ]
  return {
    kind: 'said',
    group: 'pulls',
    // With its source: two servers can each have a pull request of the same repository name and number.
    key: `pull:${text(value['source']) ?? GITHUB}:${repository}#${number}`,
    title,
    origin,
    topic,
    href: linkOf(text(value['url'])),
    isOlder: value['older'] === true,
    goTo: null,
  }
}

/** An item of `pending`, or null where it lacks what every item has. */
function pendingOf(value: unknown): PendingRow | null {
  if (!isFields(value)) {
    return null
  }
  const id = text(value['id'])
  const source = text(value['source'])
  const at = text(value['at'])
  const why = text(value['why'])
  if (id === null || source === null || at === null || why === null) {
    return null
  }
  // The time as the message gave it, to the minute: the offset is the sender's, not news to the owner.
  const where = `${source} · ${at.slice(0, 16).replace('T', ' ')}`
  return { id, who: text(value['who']), text: text(value['text']), where, words: text(value['words']), why }
}

/** A time of the core to the minute, as the message or the reading gave it: its offset is no news to the owner. */
function minute(at: string): string {
  return at.slice(0, 16).replace('T', ' ')
}

/** A window a reading could not read, as its line says it; null for one of another shape. */
function gapOf(value: unknown): string | null {
  if (!isFields(value)) {
    return null
  }
  const [from, until, reason] = [text(value['from']), text(value['until']), text(value['reason'])]
  return from === null || until === null || reason === null ? null : `not read from ${minute(from)} to ${minute(until)}: ${reason}`
}

/** A source of `sources` as its row, or null where it lacks what every source has. */
function sourceOf(value: unknown): SourceRow | null {
  if (!isFields(value)) {
    return null
  }
  const [slug, name, readUntil, failed, refused] = [text(value['slug']), text(value['name']), text(value['read_until']), text(value['failed']), text(value['refused'])]
  const gaps = Array.isArray(value['gaps']) ? value['gaps'].map(gapOf) : [null]
  if (slug === null || name === null || typeof value['off'] !== 'boolean' || typeof value['more'] !== 'number' || gaps.some(gap => gap === null)) {
    return null
  }
  const more = value['more'] > 0 ? `, ${value['more']} more to read` : ''
  const [stands, tone]: [string, SourceRow['tone']] = value['off']
    ? ['turned off', 'quiet']
    : refused !== null
      ? [`not read: ${refused}`, 'trouble']
      : [readUntil === null ? 'never read' : `read until ${minute(readUntil)}${more}`, 'plain']
  return {
    slug,
    line: `${name}: ${stands}`,
    tone,
    isSwept: !value['off'] && refused === null,
    failed,
    toolsMissing: text(value['tools_missing']),
    gaps: gaps as string[],
  }
}

// What the core says of a machine where no calendar is set up: no trouble, so the day says nothing of it.
const NO_CALENDAR = 'no calendar is set up'

/** The time of an event as its line shows it: `all day`, or its start and end to the minute. */
function eventLabel(start: string, end: string, isAllDay: boolean): string {
  return isAllDay ? 'all day' : `${start.slice(11, 16)}-${end.slice(11, 16)}`
}

/** The day of the answer as its lines, or null where it has another shape. */
function dayOf(value: unknown): DayLook | null {
  if (!isFields(value) || !Array.isArray(value['tasks']) || !Array.isArray(value['events']) || !Array.isArray(value['follow_ups'])) {
    return null
  }
  const lines: (DayLine | null)[] = [
    ...value['events'].map((event, at): DayLine | null => {
      if (!isFields(event)) {
        return null
      }
      const [title, start, end] = [text(event['title']), text(event['start']), text(event['end'])]
      return title === null || start === null || end === null
        ? null
        : { kind: 'item', key: `event:${at}`, label: eventLabel(start, end, event['all_day'] === true), tone: 'plain', text: title }
    }),
    ...value['tasks'].map((task): DayLine | null => {
      if (!isFields(task) || text(task['id']) === null || text(task['title']) === null) {
        return null
      }
      const isOverdue = task['overdue'] === true
      return {
        kind: 'item',
        key: `task:${text(task['id'])}`,
        label: isOverdue ? 'overdue' : 'due today',
        tone: isOverdue ? 'overdue' : 'dueToday',
        text: text(task['title']) ?? '',
      }
    }),
    ...value['follow_ups'].map((wait): DayLine | null => {
      if (!isFields(wait)) {
        return null
      }
      const [id, who, what] = [text(wait['id']), text(wait['who']), text(wait['text'])]
      return id === null || who === null || what === null
        ? null
        : { kind: 'item', key: `follow-up:${id}`, label: 'follow up', tone: 'dueToday', text: `${who}: ${what}` }
    }),
  ]
  if (lines.some(line => line === null)) {
    return null
  }
  const tasksNotRead = text(value['tasks_not_read'])
  const eventsNotRead = text(value['events_not_read'])
  return {
    lines: [
      ...(tasksNotRead === null ? [] : [{ kind: 'said' as const, key: 'tasks-not-read', text: `The task list could not be read: ${tasksNotRead}` }]),
      ...(eventsNotRead === null || eventsNotRead === NO_CALENDAR
        ? []
        : [{ kind: 'said' as const, key: 'events-not-read', text: `The calendar could not be read: ${eventsNotRead}` }]),
      ...(lines as DayLine[]),
    ],
  }
}

/** Each item of `value` as a row, or null where `value` is no list or one item has another shape. */
function rowsOf(value: unknown, row: (item: unknown) => RadarRow | null): RadarRow[] | null {
  if (!Array.isArray(value)) {
    return null
  }
  const rows = value.map(row)
  return rows.every(one => one !== null) ? (rows as RadarRow[]) : null
}

/**
 * The answer of `m2b radar --json`, its topics joined into the three lists: a list holds the
 * entries of every topic in the order the core gives them, then, under "Waits on you", the waiting
 * sessions and the pull requests that wait on a review, under "You wait on" the owner's own pull
 * requests. One of any other shape is could not read, never nothing open.
 */
export function parseRadar(answer: string, machine: MachineSide = NO_MACHINE_SIDE): RadarLook {
  let parsed: unknown
  try {
    parsed = JSON.parse(answer)
  } catch {
    return { state: 'failed', error: OTHER_SHAPE }
  }
  if (!isFields(parsed) || !Array.isArray(parsed['topics']) || !Array.isArray(parsed['not_read'])) {
    return { state: 'failed', error: OTHER_SHAPE }
  }
  const lists: Record<RadarList, RadarRow[]> = { promise: [], ask: [], wait: [] }
  const more: Record<RadarList, RadarRow[]> = { promise: [], ask: [], wait: [] }
  for (const topicPart of parsed['topics']) {
    if (!isFields(topicPart)) {
      return { state: 'failed', error: OTHER_SHAPE }
    }
    const topic = text(topicPart['topic'])
    const pulls = isFields(topicPart['pull_requests']) ? topicPart['pull_requests'] : {}
    const found = {
      promise: rowsOf(topicPart['promise'], item => entryOf(item, topic)),
      ask: rowsOf(topicPart['ask'], item => entryOf(item, topic)),
      wait: rowsOf(topicPart['wait'], item => entryOf(item, topic)),
      sessions: rowsOf(topicPart['sessions'] ?? [], item => sessionOf(item, topic)),
      review: rowsOf(pulls['review_requested'] ?? [], item => pullOf(item, topic, true)),
      authored: rowsOf(pulls['authored'] ?? [], item => pullOf(item, topic, false)),
    }
    if (Object.values(found).some(rows => rows === null)) {
      return { state: 'failed', error: OTHER_SHAPE }
    }
    lists.promise.push(...(found.promise ?? []))
    lists.ask.push(...(found.ask ?? []))
    lists.wait.push(...(found.wait ?? []))
    more.ask.push(...(found.sessions ?? []), ...(found.review ?? []))
    more.wait.push(...(found.authored ?? []))
  }
  const pendingItems = parsed['pending'] === undefined ? [] : Array.isArray(parsed['pending']) ? parsed['pending'].map(pendingOf) : [null]
  if (pendingItems.some(item => item === null)) {
    return { state: 'failed', error: OTHER_SHAPE }
  }
  const sources = parsed['sources'] === undefined ? [] : Array.isArray(parsed['sources']) ? parsed['sources'].map(sourceOf) : [null]
  if (sources.some(source => source === null)) {
    return { state: 'failed', error: OTHER_SHAPE }
  }
  const day = parsed['day'] === undefined ? null : dayOf(parsed['day'])
  if (parsed['day'] !== undefined && day === null) {
    return { state: 'failed', error: OTHER_SHAPE }
  }
  const sweep = parsed['sweep'] === undefined ? null : sweepOf(parsed['sweep'])
  if (parsed['sweep'] !== undefined && sweep === null) {
    return { state: 'failed', error: OTHER_SHAPE }
  }
  const listed = new Set((sources as SourceRow[]).map(source => source.slug).filter(slug => !BUILT_IN_NOT_READ.includes(slug)))
  const notSetUp = (item: Fields) => text(item['source']) === SOURCES && text(item['reason']) === NOT_SET_UP
  const hasSources = !parsed['not_read'].some(item => isFields(item) && notSetUp(item))
  // A list that names no source is said where the tab offers to set it up, and a source of the list
  // in its own part, neither again among the sources not read.
  const notRead = parsed['not_read'].flatMap(item =>
    isFields(item) && !notSetUp(item) && text(item['source']) !== null && text(item['reason']) !== null && !listed.has(text(item['source']) ?? '')
      ? [`${text(item['source'])}: ${text(item['reason'])}`]
      : [],
  )
  return {
    state: 'read',
    lists: { promise: lists.promise, ask: [...lists.ask, ...more.ask], wait: [...lists.wait, ...more.wait] },
    pending: pendingItems as PendingRow[],
    sources: sources as SourceRow[],
    day,
    sweep,
    asOf: null,
    readFailed: null,
    notRead,
    hasSources,
    ...machine,
  }
}

/** Whether a radar read holds the entry `id` as open. */
export function isOpenOn(look: Extract<RadarLook, { state: 'read' }>, id: string): boolean {
  return Object.values(look.lists).some(rows => rows.some(row => row.kind === 'entry' && row.id === id))
}

/**
 * What a row's buttons do: `close` opens the field, `cancel` closes it, Enter in the field closes
 * the entry after the undo window, `undo` takes that press back.
 */
export type RadarActions = {
  open: (id: string) => Promise<void>
  cancel: (id: string) => Promise<void>
  close: (row: Extract<RadarRow, { kind: 'entry' }>, value: string) => Promise<void>
  undo: (id: string) => Promise<void>
  /** `keep` and `drop` on an item a sweep could not file, after the undo window; `undo` takes `pendingKey(id)`. */
  keep: (row: PendingRow) => Promise<void>
  drop: (row: PendingRow) => Promise<void>
  /** `on`: turns `radar.add` on after the undo window, where `surface` is one it is turned on from. */
  turnOn: (surface: string) => Promise<void>
  undoTurnOn: () => Promise<void>
  /** `set up sources`: puts a request to set up `radar/sources.md` with the owner in the prompt box. */
  setUpSources: () => Promise<void>
  /** `daily`: sets `radar.sweep` to `daily` after the undo window. */
  sweepDaily: () => Promise<void>
  undoSweepDaily: () => Promise<void>
  /** `this folder`: sets `cockpit.folder` to this session's folder after the undo window. */
  useThisFolder: () => Promise<void>
  undoThisFolder: () => Promise<void>
  /** `sweep`: starts a sweep in the background after the undo window. */
  sweep: () => Promise<void>
  undoSweep: () => Promise<void>
  /** `go`: jumps to the Cockpit at once, writing nothing. */
  go: () => Promise<void>
  /** `go` on a waiting session's row: focuses the herdr pane it runs in at once, writing nothing. */
  goToSession: (session: string) => Promise<void>
  /** `ask` on an entry: puts it in the prompt box, after what the owner typed, for a question about it. */
  ask: (row: Extract<RadarRow, { kind: 'entry' }>, list: RadarList) => Promise<void>
}

/** The key of `on` in the tab, and of the press it makes. */
export const TURN_ON_KEY = 'radar:add-on'
const SET_UP_SOURCES_KEY = 'radar:sources'
/** The key of `daily` in the tab, and of the press it makes. */
export const SWEEP_DAILY_KEY = 'radar:sweep-daily'
/** The key of `this folder` in the tab, and of the press it makes. */
export const THIS_FOLDER_KEY = 'radar:cockpit-folder'
/** The presses of the tab that write the machine config: one change of that file at a time, with the settings' own. */
export const MACHINE_PRESS_KEYS: readonly string[] = [TURN_ON_KEY, SWEEP_DAILY_KEY, THIS_FOLDER_KEY]
/** The key of `go` on the row of the waiting session `session`. */
export function sessionGoKey(session: string): string {
  return `radar:session-go:${session}`
}

/** The key of `go` in the Cockpit's part. */
export const GO_KEY = 'radar:cockpit-go'
/** The key of `sweep` in the part `Sources`, and of the press it makes. */
export const SWEEP_KEY = 'radar:sweep'
/** The presses of the tab taken back when the pane turns away from it: nobody could take them back then. */
export const TAB_PRESS_KEYS: readonly string[] = [...MACHINE_PRESS_KEYS, SWEEP_KEY]
const FILLS_TITLE = 'How the radar fills'
const ADD_LINE = 'Sessions add what you promise and what waits on you, each entry at once, without asking you.'
const SOURCES_LINE = 'A sweep reads the mail, chats and other places radar/sources.md names; it names none yet.'
const SWEEP_LINE = 'A sweep reads them only when you start one; with daily, a session start reads them once a day, in the background.'
// What is set already, said in the part while another step is missing, so it shows the whole way.
const ADD_SET = '✓ Sessions add to the radar.'
const SWEEP_SET = '✓ A sweep reads them once a day, at a session start.'
const FOLDER_LINE =
  'Your Cockpit folder is the folder you manage your day from: a session there opens the pane on this tab and is given every entry of your radar, and in herdr go takes you to it. Take no project\'s folder. None is set.'
const FOLDER_COMMAND = 'Set it in a terminal of your own: m2b config set cockpit.folder <folder>'
// What is set, said while another step is missing: the jump in herdr, the folder alone outside it.
function folderSet(shown: string, isInHerdr: boolean): string {
  return isInHerdr ? `✓ go takes you to the session in ${shown}.` : `✓ Your Cockpit folder is ${shown}.`
}
/** How many sources a sweep reads, of those the list names: a source turned off or refused is named, not read. */
function sourcesSet(swept: number, named: number): string {
  const sources = `${named} ${named === 1 ? 'source' : 'sources'}`
  return swept === named ? `✓ A sweep reads the ${sources} radar/sources.md names.` : `✓ A sweep reads ${swept} of the ${sources} radar/sources.md names.`
}
const NOT_HERE =
  'Sessions that start from now on add to the radar; this one does not. In a new session, say what you promised whom, or type /m2b:radar to sweep your sources.'
// Below `Nothing open on the radar.` where sessions add to it: how an entry comes, with an invented person.
const EXAMPLE = 'Say in a session: "I\'ll send Dana the offer by Friday." The promise lands here.'
/** The switch `on` turns on, as the settings name it: the rule of who may turn it on and the write both take it from here. */
export const RADAR_ADD = { scope: 'machine', key: 'radar.add' } as const

/**
 * What `set up sources` puts in the prompt box, for the owner to send or change: the session names
 * the connectors it has for mail, chat and code hosts, or that it has none and where they are added;
 * proposes a source for each with the tools that only read; asks what only the owner knows; shows the
 * list and writes it on the owner's yes alone, where `m2b radar sources --json` names the file; then
 * names each line `Tools:` m2b refused, and offers a first sweep and a daily one.
 */
export const SOURCES_REQUEST = [
  'Set up the sources of my m2b radar with me.',
  'First name the connectors this session has for mail, chat and code hosts (/mcp lists them). Where it has none, say so, and that Claude Code adds one with claude mcp add or from the connectors of my claude.ai account; my radar still holds tasks, waiting sessions and pull requests.',
  'For each connector, propose a source for radar/sources.md: a `## ` heading, below it how a sweep reads it, a line `Tools:` naming only the tools that read (none that sends, drafts, moves or changes anything), where my own sent messages are, or `Outgoing: none` where nothing goes out, and what is noise.',
  'Ask me what only I know: which threads are mine, and where else I answer.',
  'Show me the whole list and write it only on my yes, to the file `m2b radar sources --json` names under `file`.',
  'Then run `m2b radar sources --json` and tell me each source whose `refused` says why it is not read.',
  'Last, offer me a first sweep with `m2b radar sweep --detach`, and a sweep once a day with `m2b settings set radar.sweep daily`.',
].join(' ')

/** What became of a press on `set up sources`: the line said below it, and whether the request is in the prompt box. */
/** What became of a press that puts text in the prompt box: the line said below it, and whether the box took it. */
export type PromptFillOutcome = { line: string; isFilled: boolean }

const ASK_A_SESSION = "Ask a session to set up your radar's sources with you."

/**
 * What the line below `set up sources` says once the request is in the prompt box, or why it is
 * not. Where no app answered, the text may have landed all the same, so the line says that.
 */
export function sourcesAsked(isFilled: boolean, refusal: string | undefined): PromptFillOutcome {
  if (isFilled) {
    return { line: 'In your prompt, after what you had typed: send it, and the session writes the list with you.', isFilled }
  }
  if (refusal === 'unanswered') {
    return { line: `No app answered: the request may be in your prompt. If it is not, ${ASK_A_SESSION.toLowerCase()}`, isFilled }
  }
  return { line: `m2b could not put it in your prompt: ${notFilled(refusal)}. ${ASK_A_SESSION}`, isFilled }
}

/** Why the prompt box took nothing, in words, from the cause Claude Code gives. */
export function notFilled(refusal: string | undefined): string {
  return refusal === 'dialog' ? 'a dialog holds the keys' : refusal === 'no_composer' ? 'this surface has no prompt box' : 'the prompt box took nothing'
}

/**
 * What the line below an entry says once `ask` put it in the prompt box, or why it did not. Claude
 * Code gives a plugin no call that hands the keys to the prompt box: they are the person's to move,
 * so the line names the key that does (Escape, which also closes the pane where it opened over the chat).
 */
export function entryAsked(isFilled: boolean, refusal: string | undefined): PromptFillOutcome {
  if (isFilled) {
    return { line: 'In your prompt, after what you had typed: Escape takes you there to write your question.', isFilled }
  }
  if (refusal === 'unanswered') {
    return { line: 'No app answered: the entry may be in your prompt.', isFilled }
  }
  return { line: `m2b could not put it in your prompt: ${notFilled(refusal)}.`, isFilled }
}

// As much of a part of an entry as `ask` puts in the prompt: a runaway text would fill the box.
const ASK_PART_MAX = 300

/**
 * A part of an entry as `ask` puts it in the owner's own prompt: one plain line without the
 * characters that draw nothing, which a mail can carry and a model reads all the same, cut at
 * `ASK_PART_MAX`. Who, what, topic and source come from sweeps that read other people's mail.
 */
function promptPart(text: string): string {
  const line = withoutHidden(plainLine(text)).trim()
  return line.length > ASK_PART_MAX ? `${line.slice(0, ASK_PART_MAX - 1)}…` : line
}

/** How the prompt names an entry of each list: from the owner's side, as he would say it. */
const ASKED_AS: Record<RadarList, (who: string) => string> = {
  promise: who => `I promised ${who}`,
  ask: who => `${who} waits on me`,
  wait: who => `I wait on ${who}`,
}

/**
 * What `ask` puts in the prompt box: the entry's id, who and what, its day, topic and source, each
 * as one plain line, and that `m2b radar --json` holds the rest, the command the radar skill answers from. Never the words it was found
 * in: they can be someone else's, and come to the session only as data it reads itself.
 */
export function askText(row: Extract<RadarRow, { kind: 'entry' }>, list: RadarList): string {
  const origin = promptPart(originOf(row))
  const entry = `${ASKED_AS[list](promptPart(row.who))}: ${promptPart(row.text)}${origin === '' ? '' : ` (${origin})`}`
  return `About the entry ${promptPart(row.id)} of my m2b radar, ${entry}. \`m2b radar --json\` holds it with the words it was found in. My question: `
}

/**
 * Above the lists, while a step is missing: each step in its order, as set or with its press. That
 * sessions add to the radar, with `on` where this surface turns it on and the command where it does
 * not, and once it is on while this session started without the tool, from when it holds; that no
 * source is set up, with `set up sources`; once sources are set, that a sweep reads them only when
 * started, with `daily`; and the Cockpit folder, with `this folder`. The part goes once every step is set.
 */
function fillsPart(
  $: EngineInterface,
  e: ResolveInput,
  look: Extract<RadarLook, { state: 'read' }>,
  presses: Record<string, BandPress>,
  actions: RadarActions,
): { spec: Omit<PartSpec, 'columns'>; body: RenderChildren[] } | null {
  const ui = $.ui.resolve(e)
  const isOnForLaterSessions = look.isAddOn && toolOffered === false
  // Only a source a sweep reads makes a daily sweep worth setting: an older core's answer names none,
  // and a sweep reads none turned off or refused.
  const swept = look.sources.filter(source => source.isSwept).length
  const hasSweepStep = look.hasSources && swept > 0
  // A step also outside herdr: a session in that folder opens the pane on this tab, wherever it runs.
  const folder = cockpit.folder
  if (look.isAddOn && look.hasSources && !isOnForLaterSessions && (look.isSweepDaily || !hasSweepStep) && folder !== null) {
    return null
  }
  const body: RenderChildren[] = []
  if (isOnForLaterSessions) {
    body.push(said(ui, NOT_HERE))
  } else if (look.isAddOn) {
    body.push(said(ui, ADD_SET, 'quiet'))
  } else {
    const pressed = presses[TURN_ON_KEY]
    body.push(said(ui, ADD_LINE))
    if (pressed?.phase === 'writing') {
      body.push(said(ui, 'turning on…', 'quiet'))
    } else if (pressed?.phase === 'waiting') {
      body.push(pressLine(ui, [{ key: undoKey(TURN_ON_KEY), label: 'undo', kind: 'default', onPress: () => void actions.undoTurnOn() }], 'turning on'))
    } else if (pressTurnsSessionSwitchOn(RADAR_ADD, true, e.surface)) {
      body.push(pressLine(ui, [{ key: TURN_ON_KEY, label: 'on', kind: 'accent', onPress: pressedOn => void actions.turnOn(pressedOn.surface) }]))
    } else {
      body.push(said(ui, 'Turned on in a terminal of your own: m2b settings set radar.add true'))
    }
    if (turnOnRefusal !== null) {
      body.push(said(ui, `not turned on: ${plainLine(turnOnRefusal)}`, 'trouble'))
    }
  }
  if (!look.hasSources) {
    body.push(said(ui, SOURCES_LINE))
    body.push(pressLine(ui, [{ key: SET_UP_SOURCES_KEY, label: 'set up sources', kind: 'default', onPress: () => void actions.setUpSources() }]))
    if (lastSourcesAsk !== null) {
      body.push(said(ui, plainLine(lastSourcesAsk.line), lastSourcesAsk.isFilled ? 'quiet' : 'trouble'))
    }
  } else if (look.sources.length > 0) {
    body.push(said(ui, sourcesSet(swept, look.sources.length), 'quiet'))
  }
  if (hasSweepStep && look.isSweepDaily) {
    body.push(said(ui, SWEEP_SET, 'quiet'))
  } else if (hasSweepStep) {
    const pressed = presses[SWEEP_DAILY_KEY]
    body.push(said(ui, SWEEP_LINE))
    if (pressed?.phase === 'writing') {
      body.push(said(ui, 'setting daily…', 'quiet'))
    } else if (pressed?.phase === 'waiting') {
      body.push(pressLine(ui, [{ key: undoKey(SWEEP_DAILY_KEY), label: 'undo', kind: 'default', onPress: () => void actions.undoSweepDaily() }], 'setting daily'))
    } else {
      body.push(pressLine(ui, [{ key: SWEEP_DAILY_KEY, label: 'daily', kind: 'accent', onPress: () => void actions.sweepDaily() }]))
    }
    if (sweepRefusal !== null) {
      body.push(said(ui, `not set: ${plainLine(sweepRefusal)}`, 'trouble'))
    }
  }
  if (folder !== null) {
    body.push(said(ui, folderSet(plainLine(folder.shown), cockpit.isInHerdr), 'quiet'))
  } else {
    body.push(said(ui, FOLDER_LINE), ...folderStep(ui, presses, actions))
  }
  return { spec: { key: 'radar:fills', title: FILLS_TITLE, waits: false }, body }
}

/** The key of the field `outcome` of the open row: one row's field is open at a time. */
export const OUTCOME_FIELD = 'radar:outcome'
// Below this width of the pane's body the label would leave the words a few characters.
const LABEL_FROM_COLUMNS = 36

function entryLine(row: Extract<RadarRow, { kind: 'entry' }>): string {
  return `${plainLine(row.who)}: ${plainLine(row.text)}`
}

/** Where a row comes from, said below its title: an entry's day, topic and source, a session's or pull request's origin and topic. */
function originOf(row: RadarRow): string {
  const parts = row.kind === 'entry' ? [row.when, row.topic, row.source] : [...row.origin, row.topic]
  return parts
    .filter(part => part !== null && part !== '')
    .map(part => plainLine(part ?? ''))
    .join(' · ')
}

/**
 * The line below a row's title, indented, so the next title reads as the next row, and in the
 * quiet color; nothing where the row says no origin.
 */
function originLine(ui: Pick<ElementTable, 'Box' | 'Text'>, key: string, row: RadarRow) {
  const origin = originOf(row)
  return origin === '' ? null : under(ui, origin, 'quiet', `origin:${key}`)
}

/**
 * A row that only says: its title, a link where it has an address, which the terminal or the
 * surface opens on a click, and where it comes from below; for a waiting session `go` below it.
 */
function saidRow($: EngineInterface, e: ResolveInput, row: Extract<RadarRow, { kind: 'said' }>, actions: RadarActions) {
  const ui = $.ui.resolve(e)
  const { Box, Link, Text } = ui
  const title = plainLine(row.title)
  return (
    <Box key={`radar:${row.key}`} flexDirection="column">
      <Text {...styleOf('strong')} wrap="wrap">
        {row.href === null ? title : <Link href={row.href}>{title}</Link>}
      </Text>
      {originLine(ui, row.key, row)}
      {sessionGoLines(ui, row, actions)}
    </Box>
  )
}

/**
 * `go` below a waiting session's row, where this session runs in herdr and the core named the pane
 * that one runs in: not on this session's own row, nor on a row with this session's pane (after
 * `/clear` the id is new, the pane the same), whose pane is the one in view. One jump to a session at
 * a time: while it runs its row says so and the other rows draw no `go`; below a row what came of
 * the last jump there, in the trouble color where it did not go.
 */
function sessionGoLines(ui: Pick<ElementTable, 'Box' | 'Button' | 'Text'>, row: Extract<RadarRow, { kind: 'said' }>, actions: RadarActions) {
  const goTo = row.goTo
  if (goTo === null || !cockpit.isInHerdr || goTo.session === ownSession || goTo.pane === cockpit.pane) {
    return null
  }
  const lines: RenderChildren[] = []
  if (goingToSession === goTo.session) {
    lines.push(under(ui, 'going to the session…', 'quiet', `going:${row.key}`))
  } else if (goingToSession === null) {
    const go: ButtonSpec = { key: sessionGoKey(goTo.session), label: 'go', kind: 'accent', onPress: () => void actions.goToSession(goTo.session) }
    lines.push(pressLine(ui, [go], 'to its pane', `go:${row.key}`))
  }
  const gone = lastGoneToSession?.session === goTo.session ? lastGoneToSession.gone : null
  if (gone?.kind === 'answered') {
    lines.push(under(ui, gone.message, gone.isInTheWay ? 'trouble' : 'quiet', `gone:${row.key}`))
  } else if (gone?.kind === 'failed') {
    lines.push(under(ui, `not gone: ${gone.error}`, 'trouble', `gone:${row.key}`))
  }
  return lines
}

/**
 * One entry on its lines: who and what, its day and topic in the quiet color, and `close`; once
 * pressed, `cancel` in its place and the field `outcome` below. While a press waits, `undo` and
 * what it will do, the entry below; while it writes, that line alone; what the command refused
 * stands below the row until the next press there.
 */
function entryRow(
  $: EngineInterface,
  e: ResolveInput,
  row: Extract<RadarRow, { kind: 'entry' }>,
  list: RadarList,
  pressed: BandPress | undefined,
  actions: RadarActions,
  columns: number,
) {
  const ui = $.ui.resolve(e)
  const { Box, Input, Text } = ui
  const what = doing.get(row.id) ?? { words: 'closing', line: entryLine(row) }
  if (pressed?.phase === 'writing') {
    return <Box key={`radar:${row.id}`}>{said(ui, `${what.words}: ${plainLine(what.line)}`, 'quiet')}</Box>
  }
  if (pressed?.phase === 'waiting') {
    return (
      <Box key={`radar:${row.id}`} flexDirection="column">
        {pressLine(ui, [{ key: undoKey(row.id), label: 'undo', kind: 'default', onPress: () => actions.undo(row.id) }], what.words)}
        <Text wrap="wrap">{plainLine(what.line)}</Text>
      </Box>
    )
  }
  const isClosing = closing?.id === row.id
  const toggle: ButtonSpec = isClosing
    ? { key: `cancel:${row.id}`, label: 'cancel', kind: 'quiet', onPress: () => void actions.cancel(row.id) }
    : { key: `close:${row.id}`, label: 'close', kind: 'quiet', onPress: () => void actions.open(row.id) }
  const ask: ButtonSpec = { key: askKey(row.id), label: 'ask', kind: 'quiet', onPress: () => void actions.ask(row, list) }
  const refusal = refusals.get(row.id)
  const asked = lastAsk?.id === row.id ? lastAsk.asked : null
  return (
    <Box key={`radar:${row.id}`} flexDirection="column">
      <Box flexDirection="row" columnGap={1}>
        <Text {...styleOf('strong')} wrap="wrap">
          {entryLine(row)}
        </Text>
        <Box flexShrink={0} flexDirection="row" columnGap={1}>
          {button(ui, ask)}
          {button(ui, toggle)}
        </Box>
      </Box>
      {originLine(ui, row.id, row)}
      {isClosing && closing !== null && (
        <Input
          key={OUTCOME_FIELD}
          {...(columns >= LABEL_FROM_COLUMNS ? { label: 'outcome', placeholder: 'what became of it' } : { placeholder: 'outcome' })}
          // Drawn as a plain line: a control character in a drawn text makes the engine refuse the pane.
          value={plainLine(closing.draft)}
          submitLabel="close"
          onInput={value => typedOutcome(row.id, value)}
          onSubmit={value => void actions.close(row, value)}
        />
      )}
      {asked !== null && under(ui, asked.line, asked.isFilled ? 'quiet' : 'trouble', `asked:${row.id}`)}
      {refusal !== undefined && under(ui, `m2b could not close it: ${plainLine(refusal)}`, 'trouble')}
    </Box>
  )
}

/** The key of `ask` on the entry `id`. */
export function askKey(id: string): string {
  return `ask:${id}`
}

/** The title of an item a sweep could not file: who and what, or that the message was not kept. */
export function pendingLine(row: PendingRow): string {
  return row.who === null || row.text === null ? 'A message, not kept' : `${plainLine(row.who)}: ${plainLine(row.text)}`
}

/**
 * One item a sweep could not file: who and what with `keep` and `drop`, where and when, the words and
 * why below in the quiet color; one without words has `drop` alone. A press waits and writes as `close`
 * does, and what the core refused stands below the row until the next press there.
 */
function pendingRow($: EngineInterface, e: ResolveInput, row: PendingRow, pressed: BandPress | undefined, actions: RadarActions) {
  const ui = $.ui.resolve(e)
  const { Box, Text } = ui
  const key = pendingKey(row.id)
  // The press outlives this module's note of it when the pane turns away and back: its action names the verb.
  const what = doing.get(key) ?? { words: pressed?.action === 'keep' ? 'keeping' : 'dropping', line: pendingLine(row) }
  if (pressed?.phase === 'writing') {
    return <Box key={`radar:${key}`}>{said(ui, `${what.words}: ${plainLine(what.line)}`, 'quiet')}</Box>
  }
  if (pressed?.phase === 'waiting') {
    return (
      <Box key={`radar:${key}`} flexDirection="column">
        {pressLine(ui, [{ key: undoKey(key), label: 'undo', kind: 'default', onPress: () => actions.undo(key) }], what.words)}
        <Text wrap="wrap">{plainLine(what.line)}</Text>
      </Box>
    )
  }
  const buttons: ButtonSpec[] = [
    ...(row.words === null ? [] : [{ key: `keep:${row.id}`, label: 'keep', kind: 'accent' as const, onPress: () => void actions.keep(row) }]),
    { key: `drop:${row.id}`, label: 'drop', kind: 'quiet', onPress: () => void actions.drop(row) },
  ]
  const refusal = refusals.get(key)
  return (
    <Box key={`radar:${key}`} flexDirection="column">
      <Box flexDirection="row" columnGap={1}>
        <Text {...styleOf('strong')} wrap="wrap">
          {pendingLine(row)}
        </Text>
        {buttons.map(spec => (
          <Box key={spec.key} flexShrink={0}>
            {button(ui, spec)}
          </Box>
        ))}
      </Box>
      {under(ui, plainLine(row.where), 'quiet', `where:${key}`)}
      {row.words !== null && under(ui, `"${plainLine(row.words)}"`, 'quiet', `words:${key}`)}
      {under(ui, plainLine(row.why), 'quiet', `why:${key}`)}
      {refusal !== undefined && under(ui, `m2b could not ${plainLine(refusal)}`, 'trouble')}
    </Box>
  )
}

/** The one line the pull requests nobody touched for 30 days stand in. */
function olderPulls(count: number): string {
  return `${count} older pull ${count === 1 ? 'request' : 'requests'}, not touched for 30 days`
}

/** A line of the day: its label in a column of its own, in its tone, and what it is; or a line that says what failed. */
function dayLine(ui: Pick<ElementTable, 'Box' | 'Text'>, line: DayLine) {
  const { Box, Text } = ui
  if (line.kind === 'said') {
    return <Box key={`day:${line.key}`}>{said(ui, plainLine(line.text), 'trouble')}</Box>
  }
  return (
    <Box key={`day:${line.key}`} flexDirection="row" columnGap={1}>
      <Text {...styleOf(line.tone)}>{line.label.padEnd(DAY_COLUMN)}</Text>
      <Text wrap="wrap">{plainLine(line.text)}</Text>
    </Box>
  )
}

/** A list's rows: its entries first, then each group of rows that only say under a line naming the group. */
function listBody(
  $: EngineInterface,
  e: ResolveInput,
  list: RadarList,
  rows: readonly RadarRow[],
  presses: Record<string, BandPress>,
  actions: RadarActions,
  columns: number,
) {
  const ui = $.ui.resolve(e)
  const { Box } = ui
  const entries = rows.flatMap(row => (row.kind === 'entry' ? [entryRow($, e, row, list, presses[radarPressKey(row.id)], actions, columns)] : []))
  const groups = GROUPS.flatMap(({ group, title }) => {
    const ofGroup = rows.flatMap(row => (row.kind === 'said' && row.group === group ? [row] : []))
    const older = ofGroup.filter(row => row.isOlder).length
    const inGroup = ofGroup.filter(row => !row.isOlder).map(row => saidRow($, e, row, actions))
    const olderLine = older === 0 ? [] : [<Box key={`older:${group}`}>{said(ui, olderPulls(older), 'quiet')}</Box>]
    return ofGroup.length === 0 ? [] : [<Box key={`group:${group}`}>{said(ui, title, 'quiet')}</Box>, ...inGroup, ...olderLine]
  })
  return [...entries, ...groups]
}

/**
 * Each source of the list on its line, and below it, indented, what its last reading failed on, that
 * it names no tools where m2b says so, and each window not read.
 */
function sourceRow(ui: Pick<ElementTable, 'Box' | 'Text'>, row: SourceRow) {
  const { Box } = ui
  return (
    <Box key={`radar:source:${row.slug}`} flexDirection="column">
      {said(ui, plainLine(row.line), row.tone)}
      {row.failed !== null && under(ui, `last reading failed: ${plainLine(row.failed)}`, 'trouble', `failed:${row.slug}`)}
      {row.toolsMissing !== null && under(ui, plainLine(row.toolsMissing), 'trouble', `tools:${row.slug}`)}
      {row.gaps.map((gap, at) => under(ui, plainLine(gap), 'quiet', `gap:${row.slug}:${at}`))}
    </Box>
  )
}

/**
 * How the Cockpit folder is set from here: `this folder` with the session's own folder beside it,
 * which `m2b config set` writes once the undo window is over; what the core refused below it. Where
 * Claude Code names no folder of the session, the command that sets one.
 */
function folderStep(ui: Pick<ElementTable, 'Box' | 'Button' | 'Text'>, presses: Record<string, BandPress>, actions: RadarActions): RenderChildren[] {
  const here = cockpit.here
  if (here === null) {
    return [said(ui, FOLDER_COMMAND)]
  }
  const pressed = presses[THIS_FOLDER_KEY]
  if (pressed?.phase === 'writing') {
    return [said(ui, 'setting the Cockpit folder…', 'quiet')]
  }
  if (pressed?.phase === 'waiting') {
    return [pressLine(ui, [{ key: undoKey(THIS_FOLDER_KEY), label: 'undo', kind: 'default', onPress: () => void actions.undoThisFolder() }], 'setting the Cockpit folder')]
  }
  const lines: RenderChildren[] = [
    pressLine(ui, [{ key: THIS_FOLDER_KEY, label: 'this folder', kind: 'accent', onPress: () => void actions.useThisFolder() }], plainLine(here.shown)),
  ]
  if (folderRefusal !== null) {
    lines.push(said(ui, `not set: ${plainLine(folderRefusal)}`, 'trouble'))
  }
  return lines
}

const COCKPIT_TITLE = 'Your Cockpit'

/**
 * The Cockpit's part, first in the tab where `cockpit.folder` is set: in herdr `go` to the session in
 * that folder, and below it what came of the last jump, in the trouble color where something stands
 * in the way; outside herdr the folder and that the jump to it needs herdr.
 */
function cockpitPart(
  ui: Pick<ElementTable, 'Box' | 'Button' | 'Text'>,
  opening: string,
  actions: RadarActions,
): { spec: Omit<PartSpec, 'columns'>; body: RenderChildren[] } | null {
  const { folder, isInHerdr } = cockpit
  if (folder === null) {
    return null
  }
  const shown = plainLine(folder.shown)
  const spec = { key: 'radar:cockpit', title: COCKPIT_TITLE, waits: false }
  if (!isInHerdr) {
    return { spec, body: [said(ui, `${shown}: the jump to it needs herdr.`, 'quiet')] }
  }
  if (goingFor === opening) {
    return { spec, body: [said(ui, `going to ${shown}…`, 'quiet')] }
  }
  const body = [pressLine(ui, [{ key: GO_KEY, label: 'go', kind: 'accent', onPress: () => void actions.go() }], `to the session in ${shown}`)]
  if (lastGone?.kind === 'answered') {
    body.push(said(ui, lastGone.message, lastGone.isInTheWay ? 'trouble' : 'quiet'))
  } else if (lastGone?.kind === 'failed') {
    body.push(said(ui, `not gone: ${lastGone.error}`, 'trouble'))
  }
  return { spec, body }
}

/**
 * Below the sources: `sweep`, which starts one in the background after the undo window, where a sweep
 * reads at least one; `sweeping…` while one runs; what the core refused on the last press, and how the
 * last sweep ended where it failed or left sources to read.
 */
function sweepLines(
  ui: Pick<ElementTable, 'Box' | 'Button' | 'Text'>,
  look: Extract<RadarLook, { state: 'read' }>,
  presses: Record<string, BandPress>,
  actions: RadarActions,
) {
  if (isSweeping(look)) {
    return [said(ui, 'sweeping…', 'quiet')]
  }
  if (!look.sources.some(source => source.isSwept)) {
    return []
  }
  const pressed = presses[SWEEP_KEY]
  const lines =
    pressed?.phase === 'writing'
      ? [said(ui, 'starting a sweep…', 'quiet')]
      : pressed?.phase === 'waiting'
        ? [pressLine(ui, [{ key: undoKey(SWEEP_KEY), label: 'undo', kind: 'default', onPress: () => void actions.undoSweep() }], 'starting a sweep')]
        : [pressLine(ui, [{ key: SWEEP_KEY, label: 'sweep', kind: 'default', onPress: () => void actions.sweep() }])]
  if (sweepStartRefusal !== null) {
    lines.push(said(ui, `not started: ${plainLine(sweepStartRefusal)}`, 'trouble'))
  } else if (look.sweep?.ended === 'failed') {
    lines.push(said(ui, `the last sweep failed: ${plainLine(look.sweep.reason ?? 'no reason given')}`, 'trouble'))
  } else if (look.sweep?.ended === 'behind') {
    lines.push(said(ui, `the last sweep left sources to read: ${plainLine(look.sweep.reason ?? 'no reason given')}`, 'quiet'))
  }
  return lines
}

/**
 * The line above the first part: while the tab shows the answer the core kept, when it was read and
 * that the fresh read runs; where the last read failed, why, after that time where there is one.
 */
function asOfLine(ui: Pick<ElementTable, 'Box' | 'Text'>, look: Extract<RadarLook, { state: 'read' }>) {
  const since = look.asOf === null ? '' : `as of ${look.asOf} · `
  if (look.readFailed !== null) {
    return said(ui, `${since}m2b could not read the radar now: ${plainLine(look.readFailed)}`, 'trouble')
  }
  return look.asOf === null ? null : said(ui, `${since}reading the radar…`, 'quiet')
}

/** The tab's view: the Cockpit, how the radar fills, the day, the sources, what waits for a yes, each list that holds something, then the sources not read. */
export function radarPane(
  $: EngineInterface,
  e: ResolveInput,
  opening: string,
  look: RadarLook,
  presses: Record<string, BandPress>,
  actions: RadarActions,
  columns: number,
  isStart = false,
) {
  const ui = $.ui.resolve(e)
  const cockpitAt = cockpitPart(ui, opening, actions)
  const cockpitFramed = cockpitAt === null ? [] : [part(ui, { ...cockpitAt.spec, columns }, cockpitAt.body)]
  if (look.state !== 'read') {
    const line =
      look.state === 'reading' ? said(ui, READING, 'quiet') : said(ui, `m2b could not read the radar: ${plainLine(look.error)}`, 'trouble')
    return [...cockpitFramed, part(ui, { key: 'radar', title: OPEN, waits: false, columns }, [line])]
  }
  const lead = asOfLine(ui, look)
  // The line that says when the kept answer was read leads the first part drawn, whichever it is.
  let isLeadPlaced = false
  const framed = (spec: Omit<PartSpec, 'columns'>, body: readonly RenderChildren[]) => {
    const withLead = lead === null || isLeadPlaced ? body : [lead, ...body]
    isLeadPlaced = true
    return part(ui, { ...spec, columns }, withLead)
  }
  // Built first where it is drawn first, so the line of when the answer was read leads it.
  const pendingPart = (): RenderChildren[] =>
    look.pending.length === 0
      ? []
      : [
          framed(
            { key: 'radar:pending', title: PENDING_TITLE, waits: false },
            look.pending.map(row => pendingRow($, e, row, presses[radarPressKey(pendingKey(row.id))], actions)),
          ),
        ]
  const pendingFirst = isStart ? pendingPart() : []
  const fills = fillsPart($, e, look, presses, actions)
  const fillsFramed = fills === null ? [] : [framed(fills.spec, fills.body)]
  const todayPart =
    look.day === null || look.day.lines.length === 0
      ? []
      : [framed({ key: 'radar:today', title: TODAY_TITLE, waits: false }, look.day.lines.map(line => dayLine(ui, line)))]
  const sourcesPart =
    look.sources.length === 0
      ? []
      : [
          framed({ key: 'radar:source-state', title: SOURCES_TITLE, waits: false }, [
            ...look.sources.map(row => sourceRow(ui, row)),
            ...sweepLines(ui, look, presses, actions),
          ]),
        ]
  const pendingAfter = isStart ? [] : pendingPart()
  const shown = LISTS.filter(({ list }) => look.lists[list].length > 0)
  const parts =
    shown.length === 0
      ? [framed({ key: 'radar', title: OPEN, waits: false }, [said(ui, NOTHING_OPEN, 'quiet'), ...(look.isAddOn ? [said(ui, EXAMPLE, 'quiet')] : [])])]
      : shown.map(({ list, title }) => framed({ key: `radar:${list}`, title, waits: false }, listBody($, e, list, look.lists[list], presses, actions, columns)))
  const notRead =
    look.notRead.length === 0
      ? []
      : [framed({ key: 'radar:not-read', title: NOT_READ, waits: false }, look.notRead.map(line => said(ui, plainLine(line), 'quiet')))]
  // The Cockpit, how the radar fills, the day, then where each source stands and what waits for a yes,
  // then the three lists and the sources not read. The radar's parts are built in that order, so the
  // lead, which is about the radar's answer, lands in the first of them. Where the tab is the start
  // view, what a sweep asks stands first, below what m2b asks, so every answer waits at the top.
  return isStart
    ? [...pendingFirst, ...cockpitFramed, ...fillsFramed, ...todayPart, ...sourcesPart, ...parts, ...notRead]
    : [...cockpitFramed, ...fillsFramed, ...todayPart, ...sourcesPart, ...pendingAfter, ...parts, ...notRead]
}
