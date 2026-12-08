import type { EngineInterface } from 'claude-code'

import { m2bHome } from './m2b'
import { sessionIdOf } from './session'

/*
 * What this session is doing, for the radar: one file per session in the machine's state folder,
 * `~/.local/state/m2b/sessions/<session id>.json`. The core's `m2b radar` lists a session that
 * waits on the person, or that ended its last answer with a question, under "Waits on you".
 *
 * The file holds the session's folder, its status, what it waits on, since when, the last 300
 * characters of its last answer, and in herdr the pane it runs in (`HERDR_PANE_ID`), which the
 * Cockpit's `go` focuses: enough to say what it asked and to go there, nothing of what the person typed.
 * It is this machine's: a session runs here. Code writes it, so no model has to remember to.
 *
 * The status is read from `$.session.info()` every `LOOK_EVERY_MS` and at the end of each turn,
 * and written where it changed. The event `session.state` would say it at once, but a Claude Code
 * that does not know that event refuses to load a module that hooks it, band and pane with it; a
 * Claude Code whose session info holds no state leaves the file unwritten, and the radar lists no
 * session from it.
 */

const FOLDER = '.local/state/m2b/sessions'
/** How much of the last answer the file keeps: the question it ended with, as a rule. */
export const ANSWER_KEPT = 300
/** How often the status is looked at: a session that starts to wait is in the radar this much later at most. */
export const LOOK_EVERY_MS = 30_000

/**
 * What the session info's `state` holds. Claude Code exports a type for it only from 2.1.334 on,
 * and m2b loads from 2.1.326, so the module describes it itself.
 */
type SessionState = { status: 'busy' | 'waiting' | 'idle'; waitingFor?: string }

type Known = { status: SessionState['status']; waitingFor: string | undefined; sinceMs: number; answer: string }

/**
 * A file unchanged is written again after this long: `m2b radar` removes the file of a session
 * Claude Code does not list, and one it removed by mistake comes back.
 */
export const REWRITE_AFTER_MS = 5 * 60_000

// What this module last wrote for the session; a reload of the mod starts it over, and the next look writes it again.
let written: { session: string; value: Known; atMs: number } | null = null

/** A look at what the session does; written where it changed since the last look. */
export async function lookAtState($: EngineInterface): Promise<void> {
  await note($, null)
}

/** The end of a turn of the main conversation: its answer, which may end in a question. */
export async function noteAnswer($: EngineInterface, answer: string): Promise<void> {
  await note($, answer.trimEnd().slice(-ANSWER_KEPT))
}

// The looks and the ends of turns run one after the other: two at once would read the same last
// value, and the later write could put an older answer back.
let pending: Promise<void> = Promise.resolve()

function note($: EngineInterface, answer: string | null): Promise<void> {
  pending = pending.then(() => write($, answer))
  return pending
}

async function write($: EngineInterface, answer: string | null): Promise<void> {
  try {
    const state = await stateOf($)
    const session = await sessionIdOf($)
    const home = await m2bHome($)
    if (state === null || session === null || home === undefined || !isSafe(session)) {
      return
    }
    const nowMs = await $.clock.now()
    const before = written !== null && written.session === session ? written.value : null
    // The end of a turn begins a new stretch: a turn shorter than a look leaves the status as it was.
    const isSame =
      answer === null && before !== null && before.status === state.status && before.waitingFor === state.waitingFor
    const value: Known = {
      status: state.status,
      waitingFor: state.waitingFor,
      sinceMs: isSame ? before.sinceMs : nowMs,
      answer: answer ?? before?.answer ?? '',
    }
    const isFresh = written !== null && nowMs - written.atMs < REWRITE_AFTER_MS
    if (isSame && value.answer === before.answer && isFresh) {
      return
    }
    const pane = await paneOf($)
    const file = {
      session,
      folder: await folderOf($),
      ...(pane === null ? {} : { pane }),
      status: value.status,
      ...(value.waitingFor === undefined ? {} : { waitingFor: value.waitingFor }),
      since: new Date(value.sinceMs).toISOString(),
      answer: value.answer,
      endsInQuestion: value.answer.endsWith('?'),
    }
    await $.fs.write(`${home}/${FOLDER}/${session}.json`, JSON.stringify(file))
    written = { session, value, atMs: nowMs }
  } catch {
    // The radar misses this session until the next look; the session itself goes on as it was.
  }
}

/** What the session does, as its info says; null where the info holds no state. */
async function stateOf($: EngineInterface): Promise<SessionState | null> {
  const info: unknown = await $.session.info()
  const state = typeof info === 'object' && info !== null ? (info as { state?: unknown }).state : undefined
  if (typeof state !== 'object' || state === null) {
    return null
  }
  const { status, waitingFor } = state as Record<string, unknown>
  if (status !== 'busy' && status !== 'waiting' && status !== 'idle') {
    return null
  }
  return typeof waitingFor === 'string' ? { status, waitingFor } : { status }
}

/** The folder the session runs in, or null where the engine cannot say: the file is written all the same. */
async function folderOf($: EngineInterface): Promise<string | null> {
  try {
    const folder: unknown = await $.session.cwd()
    return typeof folder === 'string' && folder !== '' ? folder : null
  } catch {
    return null
  }
}

/** The herdr pane this session runs in, or null outside herdr. */
async function paneOf($: EngineInterface): Promise<string | null> {
  const pane = await $.env.get('HERDR_PANE_ID').catch(() => undefined)
  return typeof pane === 'string' && pane !== '' ? pane : null
}

/** A session id names its file: one that could lead out of the folder is no name. */
function isSafe(session: string): boolean {
  return /^[A-Za-z0-9._-]+$/.test(session) && !session.startsWith('.')
}
