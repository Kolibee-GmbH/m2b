import type { BandHealth, CurateRefusal, LessonStanding } from '../types'
import { dayInWords, timeOrDay } from './moment'
import { plainLine } from './plain-text'

export const COULD_NOT_LOOK = 'could not look'
// The same in the pane, where a line is a sentence: the band's answer came without a part about m2b itself.
const COULD_NOT_LOOK_AT_ITSELF = 'm2b could not look at how it stands.'

const MAX_LENGTH = 79
const NOT_REACHABLE = 'not reachable'

type JsonObject = Record<string, unknown>

function isObject(value: unknown): value is JsonObject {
  return typeof value === 'object' && value !== null && !Array.isArray(value)
}

/**
 * The status line for one `m2b status --json` answer: what is wrong with m2b, in one line shorter
 * than 80 characters, or null while nothing is. Claude Code draws a plugin's status line as a
 * warning, with its sign and in the warning color, so a line while all is well would warn all day:
 * when m2b last curated and what waits in the inbox are said by `curationLine`, for the pane.
 * What waits for an answer is the band's.
 */
export function statusLine(answer: unknown): string | null {
  if (!isObject(answer)) {
    return COULD_NOT_LOOK
  }
  const parts = troublesOf(answer).map(trouble => trouble.status)
  return parts.length === 0 ? null : fit(parts.join(' · '))
}

/**
 * How m2b stands, for the pane's part about m2b itself: `curationLine`, and each thing that is
 * wrong as a sentence with its reason, where the answer names one. The status line has room for
 * what is wrong alone; why stands here.
 */
export function healthOf(answer: unknown, nowMs: number): BandHealth {
  if (!isObject(answer)) {
    return { ...NOT_KNOWN, troubles: [COULD_NOT_LOOK_AT_ITSELF] }
  }
  return {
    curation: curationLine(answer, nowMs),
    troubles: troublesOf(answer).map(({ sentence, reason }) => (reason === null ? `${sentence}.` : `${sentence}: ${plainLine(reason)}`)),
    // Where the store does not name its curating machine, whether this one curates is not known.
    curates: curatingMachineOf(answer) === null ? null : answer['this_machine_curates'] === true,
    isCurating: isRunning(answer['run']),
    ...lessonsPart(answer['lessons']),
  }
}

/** A lesson in the owner's words: its sentence, and the words of each correction counted since it was kept. */
/**
 * What the session read of a lesson and keeps to itself: its sentence, the words of its corrections,
 * and how it is kept (`for`, `words`, `unless`) where `m2b status` gave it, for a rewrite that keeps it so.
 */
export type LessonWords = {
  sentence: string
  correctedBy: readonly string[]
  kept?: { for: string; words: readonly string[]; unless: readonly string[] }
}

/**
 * The words of each lesson `m2b status --json` names in its part `lessons`, by the lesson's name:
 * its sentence and what the owner typed when they corrected Claude on it again, which the answer
 * the sessions share leaves out. Null where the answer has no such part, as one of the tasks
 * alone, which says nothing of the lessons.
 */
export function lessonWordsOf(status: unknown): ReadonlyMap<string, LessonWords> | null {
  const each = isObject(status) && isObject(status['lessons']) ? status['lessons']['each'] : undefined
  if (!Array.isArray(each)) {
    return null
  }
  const named = each.filter(isObject).filter(lesson => typeof lesson['name'] === 'string' && typeof lesson['sentence'] === 'string')
  return new Map(
    named.map(lesson => {
      const correctedBy = texts(lesson['corrected_by'])
      const target = lesson['for']
      const kept = typeof target === 'string' ? { kept: { for: target, words: texts(lesson['words']), unless: texts(lesson['unless']) } } : {}
      return [String(lesson['name']), { sentence: String(lesson['sentence']), correctedBy, ...kept }]
    }),
  )
}

function texts(value: unknown): string[] {
  return Array.isArray(value) ? value.filter((one): one is string => typeof one === 'string') : []
}

function lessonsPart(part: unknown): { lessons?: LessonStanding[] } {
  const each = isObject(part) ? part['each'] : undefined
  const lessons = Array.isArray(each) ? each.map(lessonOf).filter((one): one is LessonStanding => one !== null) : []
  return lessons.length === 0 ? {} : { lessons }
}

function lessonOf(value: unknown): LessonStanding | null {
  if (!isObject(value)) {
    return null
  }
  const { name, kind, kept, corrected_again: again, fired, calls, last_corrected: last, waits } = value
  if (typeof name !== 'string' || typeof kind !== 'string' || typeof kept !== 'string') {
    return null
  }
  if (again !== null && !isCount(again)) {
    return null
  }
  const counted = isCount(fired) && isCount(calls) ? { fired, calls } : {}
  const lastCorrected = typeof last === 'string' && DAY.test(last) ? { lastCorrected: last } : {}
  const waiting: { waits?: 'drop' | 'rewrite' } = waits === 'drop' || waits === 'rewrite' ? { waits } : {}
  const marking = value['marked'] === true ? { marked: true } : {}
  return { name, kind, kept, correctedAgain: again, ...counted, ...lastCorrected, ...waiting, ...marking }
}

const DAY = /^\d{4}-\d{2}-\d{2}$/

function isCount(value: unknown): value is number {
  return typeof value === 'number' && Number.isInteger(value) && value >= 0
}

/** Whether a lesson is one, as a session shares it with the others: every count a count. */
export function isLessonStanding(value: unknown): value is LessonStanding {
  return (
    isObject(value) &&
    (value['fired'] === undefined || isCount(value['fired'])) &&
    (value['calls'] === undefined || isCount(value['calls'])) &&
    lessonOf({ ...value, corrected_again: value['correctedAgain'], last_corrected: value['lastCorrected'] }) !== null
  )
}

/** A share rounded as `m2b status` rounds it, in Python: a half to the even number. */
function halfToEven(exact: number): number {
  const floor = Math.floor(exact)
  if (exact - floor !== 0.5) {
    return Math.round(exact)
  }
  return floor % 2 === 0 ? floor : floor + 1
}

/**
 * How one lesson does since it was kept, in words, for the line below its sentence: "kept 20 Nov,
 * not corrected since", and for a lesson about a command "kept 20 Nov, fired 1 time in 40 Bash
 * calls (2%), corrected 2 times, last 5 Dec". What waits for the next run comes last. `nowMs` is the
 * moment the year is said against.
 */
export function lessonStanding(lesson: LessonStanding, nowMs: number): string {
  const parts = [`kept ${dayInWords(lesson.kept, nowMs)}`]
  if (lesson.fired !== undefined && lesson.calls !== undefined) {
    const share = lesson.calls > 0 ? ` (${halfToEven((100 * lesson.fired) / lesson.calls)}%)` : ''
    parts.push(`fired ${times(lesson.fired)} in ${lesson.calls} Bash calls${share}`)
  }
  if (lesson.correctedAgain === null) {
    parts.push('corrections not counted')
  } else if (lesson.correctedAgain === 0) {
    parts.push('not corrected since')
  } else {
    const last = lesson.lastCorrected === undefined ? '' : `, last ${dayInWords(lesson.lastCorrected, nowMs)}`
    parts.push(`corrected ${times(lesson.correctedAgain)}${last}`)
  }
  const waits = lesson.waits === undefined ? '' : `; ${WAITS[lesson.waits]}, waits for the next run`
  return `${parts.join(', ')}${waits}`
}

const WAITS: Readonly<Record<NonNullable<LessonStanding['waits']>, string>> = { drop: 'dropped', rewrite: 'rewritten' }

/** Whether a lesson is marked as not working, as `m2b status` says: corrected lately or often. */
export function isMarked(lesson: LessonStanding): boolean {
  return lesson.marked === true
}

/**
 * The one line the Overview says of the lessons: how many are marked among how many there are, or
 * that none is; null where there is none.
 */
export function lessonsSummary(lessons: readonly LessonStanding[]): string | null {
  if (lessons.length === 0) {
    return null
  }
  const marked = lessons.filter(isMarked).length
  return marked === 0 ? `Lessons: ${lessons.length} kept, none corrected lately` : `Lessons: ${marked} of ${lessons.length} corrected lately`
}

/** What a lesson says: its sentence among `words`, where this session read it, else its file's name. */
export function lessonTitle(lesson: LessonStanding, words: ReadonlyMap<string, LessonWords>): string {
  return plainLine(words.get(lesson.name)?.sentence ?? lesson.name)
}

/**
 * What the owner typed each time they corrected Claude on a lesson again, quoted, where this session
 * read it: two lessons can be near each other, and only the words show which one a correction was
 * counted for.
 */
export function lessonCorrections(lesson: LessonStanding, words: ReadonlyMap<string, LessonWords>): string[] {
  return (words.get(lesson.name)?.correctedBy ?? []).map(said => `"${plainLine(said)}"`)
}

function times(count: number): string {
  return count === 1 ? '1 time' : `${count} times`
}

/** The machine that curates the store, as the status part names it; null where it names none. */
export function curatingMachineOf(answer: unknown): string | null {
  return isObject(answer) ? textOrNull(answer['curating_machine']) : null
}

/** How m2b stands where it gave no answer about itself: nothing is said, and nothing is known of curation. */
export const NOT_KNOWN: BandHealth = { curation: null, troubles: [], curates: null, isCurating: false }

const CURATING = 'curating'

function isRunning(run: unknown): boolean {
  return isObject(run) && run['state'] === 'running'
}

/**
 * How m2b stands right after it started a run: the run's record says so only a moment later, and
 * until the band has read it the part about m2b must not offer a second start.
 */
export function whileCurating(health: BandHealth): BandHealth {
  return { ...health, isCurating: true, curation: CURATING }
}

/** What a start of a run in the background came to: a run, or why none, with the command's own words where it failed. */
export type RunStart = { isStarted: true } | { isStarted: false; refusal: CurateRefusal; reason: string | null }

const REFUSALS: readonly CurateRefusal[] = ['running', 'not-curating', 'not-downloaded']

/** The answer of `m2b curate --detach --json` with its kind; null for anything that is not that answer. */
function startAnswer(stdout: string): (JsonObject & { kind: string }) | null {
  let answer: unknown
  try {
    answer = JSON.parse(stdout)
  } catch {
    return null
  }
  return isObject(answer) && typeof answer['kind'] === 'string' ? { ...answer, kind: answer['kind'] } : null
}

/**
 * What a start after the answers to the proposals came to: a run, why none started, or `none-due`,
 * where the answers call for none now and nothing is wrong.
 */
export type RunAfterAnswers = RunStart | { isStarted: false; refusal: 'none-due' }

// The kinds with which the command says that no run is due now: the setting is off, curation is
// paused, a proposal still waits for its answer, nothing is kept, a run is under way already, or
// another machine curates. None of them is said: the answers wait, and the view says so.
const NO_RUN_IS_DUE: readonly string[] = ['off', 'paused', 'proposals-wait', 'nothing-kept', 'running', 'not-curating']

/** What `m2b curate --detach --after-answers --json` answered; null for anything that is not that answer. */
export function parseRunAfterAnswers(stdout: string): RunAfterAnswers | null {
  const answer = startAnswer(stdout)
  return answer !== null && NO_RUN_IS_DUE.includes(answer.kind) ? { isStarted: false, refusal: 'none-due' } : parseRunStart(stdout)
}

/** What `m2b curate --detach --json` answered; null for anything that is not that answer. */
export function parseRunStart(stdout: string): RunStart | null {
  const answer = startAnswer(stdout)
  if (answer === null) {
    return null
  }
  const { kind } = answer
  if (kind === 'started') {
    return { isStarted: true }
  }
  const refusal = REFUSALS.find(known => known === kind)
  // A kind this band does not know is told in the command's words, or by its name.
  return refusal === undefined
    ? { isStarted: false, refusal: 'failed', reason: textOrNull(answer['message']) ?? textOrNull(kind) }
    : { isStarted: false, refusal, reason: null }
}

const WHY_NO_RUN: Readonly<Record<Exclude<CurateRefusal, 'failed'>, string>> = {
  running: 'a curation run is already running on this machine',
  'not-curating': 'another machine curates the store',
  'not-downloaded': 'store.json is not downloaded on this machine',
}

/**
 * What the pane says of a press that started no run. The reasons m2b knows are said in words of
 * the band's own, which name no machine and no folder; `reason` is the command's own account of a
 * failure, which the caller keeps outside the session's state.
 */
export function noRunStarted(refusal: CurateRefusal, reason: string | null): string {
  const why = refusal === 'failed' ? (reason ?? 'm2b did not say why') : WHY_NO_RUN[refusal]
  return `No curation run started: ${why}`
}

/**
 * How curation stands while nothing is wrong, in one line: a run under way, or how many notes
 * wait in the inbox, where any do, and when m2b last curated; then that this machine starts no
 * run by itself. A count of none is not said, and nothing of a last run that failed or could not be
 * read, which `statusLine` says: null where that leaves nothing.
 */
export function curationLine(answer: unknown, nowMs: number): string | null {
  if (!isObject(answer)) {
    return null
  }
  const run = answer['run']
  const parts = [
    ...(isRunning(run) ? [CURATING] : [...inboxCount(answer['inbox']), ...lastCurated(run, nowMs)]),
    ...(answer['paused'] === true ? ['curation paused'] : []),
  ]
  return parts.length === 0 ? null : fit(parts.join(' · '))
}

/** One thing wrong with m2b: in the status line's few words, as a sentence of the pane, and why, where the answer says. */
type Trouble = { status: string; sentence: string; reason: string | null }

function textOrNull(value: unknown): string | null {
  return typeof value === 'string' && value !== '' ? value : null
}

function troublesOf(answer: JsonObject): Trouble[] {
  return [
    ...runTrouble(answer['run']),
    ...inboxTrouble(answer['inbox']),
    ...lessonsTrouble(answer['lessons']),
    ...storeTrouble(answer),
    ...backendTroubles(answer),
  ]
}

function runTrouble(run: unknown): Trouble[] {
  if (!isObject(run) || 'error' in run) {
    const reason = isObject(run) ? textOrNull(run['error']) : null
    return [{ status: 'could not read the last curation run', sentence: 'm2b could not read the last curation run', reason }]
  }
  if (run['state'] === 'failed') {
    return [{ status: 'last curation run failed', sentence: 'The last curation run failed', reason: textOrNull(run['message']) }]
  }
  return run['state'] === 'interrupted'
    ? [{ status: 'last curation run interrupted', sentence: 'The last curation run was interrupted', reason: textOrNull(run['message']) }]
    : []
}

function inboxTrouble(inbox: unknown): Trouble[] {
  if (isObject(inbox) && typeof inbox['count'] === 'number') {
    return []
  }
  const reason = isObject(inbox) ? textOrNull(inbox['error']) : null
  return [{ status: 'could not read the inbox', sentence: 'm2b could not read the inbox', reason }]
}

/** Lessons that could not be read; an m2b whose answer has no part about lessons has none to read. */
function lessonsTrouble(lessons: unknown): Trouble[] {
  if (!isObject(lessons) || !('error' in lessons)) {
    return []
  }
  return [{ status: 'could not read the lessons', sentence: 'm2b could not read the lessons', reason: textOrNull(lessons['error']) }]
}

function inboxCount(inbox: unknown): string[] {
  return isObject(inbox) && typeof inbox['count'] === 'number' && inbox['count'] > 0 ? [`${inbox['count']} in inbox`] : []
}

/** When a run last succeeded, or that none ever ran; nothing for a run that could not be read or never succeeded. */
function lastCurated(run: unknown, nowMs: number): string[] {
  if (!isObject(run) || 'error' in run) {
    return []
  }
  const succeededAt = run['last_succeeded_at']
  if (typeof succeededAt === 'string') {
    return [`curated ${timeOrDay(succeededAt, nowMs)}`]
  }
  return run['state'] === 'none' ? ['not curated yet'] : []
}

function storeTrouble(answer: JsonObject): Trouble[] {
  const reason = answer['store_error']
  return typeof reason === 'string'
    ? [{ status: 'could not read store.json', sentence: 'm2b could not read store.json', reason: textOrNull(reason) }]
    : []
}

function backendTroubles(answer: JsonObject): Trouble[] {
  const backends = answer['backends']
  if (!isObject(backends)) {
    return []
  }
  return Object.entries(backends).flatMap(([name, check]) =>
    isObject(check) && check['state'] === NOT_REACHABLE
      ? [{ status: `${name} not reachable`, sentence: `m2b could not reach the ${plainLine(name)}`, reason: textOrNull(check['detail']) }]
      : [],
  )
}

function fit(line: string): string {
  return line.length <= MAX_LENGTH ? line : `${line.slice(0, MAX_LENGTH - 1)}…`
}
