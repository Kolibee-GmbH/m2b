import type { CommandSpec, EngineInterface } from 'claude-code'

import { runM2b } from './m2b'
import { plainLine } from './plain-text'

/**
 * The jump to the owner's Cockpit, the Claude Code session in `cockpit.folder`, as `go` in the tab
 * and `/cockpit` make it. The core does the jump (`m2b cockpit go --json`): it finds the session's
 * herdr pane by its folder, starts one under a lock where none runs, and says in one sentence what
 * came of it. The jump writes nothing to the store, so there is nothing to take back and no undo.
 */

/**
 * `/cockpit` jumps to the Cockpit, also while a turn works. It breaks the `m2b-` prefix of the mod's
 * other commands: it is the one the owner types from any session. A `/cockpit` of the owner's own or
 * of another plugin keeps the name, and m2b registers none (`isCockpitNameFree`).
 */
export const COCKPIT_COMMAND: CommandSpec = {
  name: 'cockpit',
  description: 'Go to your Cockpit, the session in your Cockpit folder (m2b, with herdr)',
  immediate: true,
}

// herdr is given 20 s to start Claude in a new workspace, under the core's own 30 s for the call.
const GO_TIMEOUT_MS = 45_000
// What the core says of a jump where something stands in the way: the owner has to act on it.
const IN_THE_WAY: readonly string[] = ['trust', 'busy', 'failed']
// A jump to a session starts nothing, so only a pane herdr cannot reach stands in the way.
const SESSION_IN_THE_WAY: readonly string[] = ['failed', 'no_pane', 'no_herdr']
const OTHER_SHAPE = 'm2b answered something other than the jump'

/** What came of a jump: the core's sentence, and whether something stands in the way; or why the core gave none. */
export type Gone = { kind: 'answered'; message: string; isInTheWay: boolean } | { kind: 'failed'; error: string }

/** Jumps; `via` names what asked, the tab's `go` or `/cockpit`, for the counts `m2b status` shows. */
export async function goToCockpit($: EngineInterface, via: 'tab' | 'command'): Promise<Gone> {
  return jump($, ['cockpit', 'go', '--json', '--via', via], IN_THE_WAY)
}

/**
 * Jumps to the herdr pane of the waiting session `session`, by the pane its own band wrote down
 * (`m2b cockpit go --session`), where herdr still lists it for that session: two sessions in one
 * folder are two panes. Nothing is started.
 */
export async function goToSession($: EngineInterface, session: string): Promise<Gone> {
  // Joined to its option, so an id that begins with `-` is never read as another option.
  return jump($, ['cockpit', 'go', `--session=${session}`, '--json'], SESSION_IN_THE_WAY)
}

async function jump($: EngineInterface, args: string[], inTheWay: readonly string[]): Promise<Gone> {
  const outcome = await runM2b($, args, GO_TIMEOUT_MS)
  if (!outcome.ok) {
    return { kind: 'failed', error: plainLine(outcome.error) }
  }
  let answer: unknown
  try {
    answer = JSON.parse(outcome.stdout)
  } catch {
    return { kind: 'failed', error: OTHER_SHAPE }
  }
  const { state, message } = typeof answer === 'object' && answer !== null ? (answer as Record<string, unknown>) : {}
  if (typeof state !== 'string' || typeof message !== 'string') {
    return { kind: 'failed', error: OTHER_SHAPE }
  }
  return { kind: 'answered', message: plainLine(message), isInTheWay: inTheWay.includes(state) }
}

/**
 * What `/cockpit` answers. Text typed after it goes nowhere: asking the Cockpit from another session
 * is not built, and the answer says so, so the owner asks there.
 */
export function cockpitCommandText(gone: Gone, typed: string): string {
  const said = gone.kind === 'answered' ? gone.message : `not gone to the Cockpit: ${gone.error}`
  return typed.trim() === '' ? said : `${said} /${COCKPIT_COMMAND.name} takes no question yet: ask it there.`
}

/**
 * Whether no other command holds the name `/cockpit`: one the owner wrote, a skill or another
 * plugin's. m2b's own from an earlier start counts as free. Where Claude Code cannot list its
 * commands there is nothing to go by, and m2b registers it.
 */
export async function isCockpitNameFree($: EngineInterface): Promise<boolean> {
  try {
    const listed = await $.command.list()
    return !listed.some(command => command.name === COCKPIT_COMMAND.name && !(command.source === 'plugin' && command.plugin === 'm2b'))
  } catch {
    return true
  }
}
