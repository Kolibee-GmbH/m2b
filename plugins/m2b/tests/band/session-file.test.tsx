import { expect, test } from 'claude-code/testing'
import type { Engine } from 'claude-code/testing'

import { LOOK_EVERY_MS, REWRITE_AFTER_MS } from '../../hooks/session-file'
import { FakeM2b, HOME, SESSION_ID, start } from './harness'
import type { Files } from './harness'

const FILE = `${HOME}/.local/state/m2b/sessions/${SESSION_ID}.json`
const FOLDER = '/home/alex/work/acme-export'

type On = Parameters<typeof start>[1]
type State = { status: 'busy' | 'waiting' | 'idle'; waitingFor?: string }

/**
 * Answers `$.session.info()` with what `said.state` holds, none while it is null. False on a
 * Claude Code that knows no session state, as the oldest the mod runs on: its test kit refuses a
 * hook on `session.info`, so these tests check nothing there, and the band's own tests show that
 * the mod still loads and runs on it. The test kit has `$.session.state` from the version that
 * gives the session info its state.
 */
function answersInfo($: Engine, on: On, said: { state: State | null }): boolean {
  if (typeof ($.session as unknown as Record<string, unknown>)['state'] !== 'function') {
    return false
  }
  on('session.info', () => ({ value: { ...(said.state === null ? {} : { state: said.state }) } as never }))
  return true
}

function fileOf(files: Files): Record<string, unknown> | null {
  const text = files.get(FILE)
  return text === undefined ? null : (JSON.parse(text) as Record<string, unknown>)
}

test('a session that waits on a permission prompt writes what it waits on and since when at the next look', async ($, on) => {
  // Covers: B334
  const files: Files = new Map()
  const fake = new FakeM2b()
  const said: { state: State | null } = { state: null }
  if (!answersInfo($, on, said)) {
    return
  }
  on('session.cwd', () => ({ value: FOLDER }))
  const { clock } = await start($, on, fake, {}, files)
  said.state = { status: 'waiting', waitingFor: 'permission prompt' }

  await clock.advance(LOOK_EVERY_MS)

  expect(fileOf(files)).toEqual({
    session: SESSION_ID,
    folder: FOLDER,
    status: 'waiting',
    waitingFor: 'permission prompt',
    since: expect.stringMatching(/^2026-03-14T17:30:30\.\d{3}Z$/),
    answer: '',
    endsInQuestion: false,
  })
})

test('the end of a turn keeps the last 300 characters of the answer and whether it asks', async ($, on) => {
  // Covers: B334
  const files: Files = new Map()
  const fake = new FakeM2b()
  const said: { state: State | null } = { state: null }
  if (!answersInfo($, on, said)) {
    return
  }
  await start($, on, fake, {}, files)
  said.state = { status: 'idle' }
  const answer = `${'x'.repeat(400)} Shall I send Dana the export now? `

  await $.turn.complete({ answer, durationMs: 5, isAborted: false, turnId: 't1', reason: 'answer' })

  const file = fileOf(files)
  expect(file?.['answer']).toBe(answer.trimEnd().slice(-300))
  expect(file?.['endsInQuestion']).toBe(true)
  expect(file?.['status']).toBe('idle')
})

test('a status that stays the same keeps its since and is not written again', async ($, on) => {
  // Covers: B334
  const files: Files = new Map()
  const fake = new FakeM2b()
  const said: { state: State | null } = { state: null }
  if (!answersInfo($, on, said)) {
    return
  }
  const writes: string[] = []
  on('fs.write', (_, e) => {
    writes.push(e.path)
    files.set(e.path, e.text)
    return { value: undefined }
  })
  const { clock } = await start($, on, fake)
  said.state = { status: 'waiting', waitingFor: 'input needed' }
  await clock.advance(LOOK_EVERY_MS)
  const since = fileOf(files)?.['since']

  await clock.advance(4 * LOOK_EVERY_MS)

  expect(fileOf(files)?.['since']).toBe(since)
  expect(writes.filter(path => path === FILE)).toHaveLength(1)
  expect(fileOf(files)?.['folder']).toBeNull()
})

test('in herdr the file names the pane the session runs in', async ($, on) => {
  // Covers: B405
  const files: Files = new Map()
  const fake = new FakeM2b()
  const said: { state: State | null } = { state: null }
  if (!answersInfo($, on, said)) {
    return
  }
  const { clock } = await start($, on, fake, { HERDR_PANE_ID: 'w2-3' }, files)
  said.state = { status: 'waiting', waitingFor: 'input needed' }

  await clock.advance(LOOK_EVERY_MS)

  expect(fileOf(files)?.['pane']).toBe('w2-3')
})

test('outside herdr the file has no pane', async ($, on) => {
  // Covers: B405
  const files: Files = new Map()
  const fake = new FakeM2b()
  const said: { state: State | null } = { state: null }
  if (!answersInfo($, on, said)) {
    return
  }
  const { clock } = await start($, on, fake, {}, files)
  said.state = { status: 'waiting', waitingFor: 'input needed' }

  await clock.advance(LOOK_EVERY_MS)

  expect(fileOf(files)).not.toHaveProperty('pane')
})

test("a subagent's turn writes nothing", async ($, on) => {
  // Covers: B334
  const files: Files = new Map()
  const fake = new FakeM2b()
  const said: { state: State | null } = { state: null }
  if (!answersInfo($, on, said)) {
    return
  }
  await start($, on, fake, {}, files)
  said.state = { status: 'idle' }

  await $.turn.complete({ answer: 'Done?', durationMs: 5, isAborted: false, turnId: 't2', reason: 'answer', agentId: 'a1' })

  expect(files.has(FILE)).toBe(false)
})

test('a Claude Code whose session info holds no state writes no file, and the band runs as before', async ($, on) => {
  // Covers: B334
  const files: Files = new Map()
  if (!answersInfo($, on, { state: null })) {
    return
  }
  const { clock } = await start($, on, new FakeM2b(), {}, files)

  await clock.advance(2 * LOOK_EVERY_MS)
  await $.turn.complete({ answer: 'Done?', durationMs: 5, isAborted: false, turnId: 't3', reason: 'answer' })

  expect(files.has(FILE)).toBe(false)
})

test('a file that cannot be written is tried again at the next look', async ($, on) => {
  // Covers: B334
  const files: Files = new Map()
  let refuses = true
  on('fs.write', (_, e) => {
    if (refuses && e.path === FILE) {
      throw new Error('EACCES: permission denied')
    }
    files.set(e.path, e.text)
    return { value: undefined }
  })
  const fake = new FakeM2b()
  const said: { state: State | null } = { state: null }
  if (!answersInfo($, on, said)) {
    return
  }
  const { clock } = await start($, on, fake)
  said.state = { status: 'waiting', waitingFor: 'input needed' }
  await clock.advance(LOOK_EVERY_MS)
  refuses = false

  await clock.advance(LOOK_EVERY_MS)

  expect(fileOf(files)?.['status']).toBe('waiting')
})

test('the end of a turn begins a new stretch though the status reads the same', async ($, on) => {
  // Covers: B334
  const files: Files = new Map()
  const fake = new FakeM2b()
  const said: { state: State | null } = { state: { status: 'idle' } }
  if (!answersInfo($, on, said)) {
    return
  }
  const { clock } = await start($, on, fake, {}, files)
  await $.turn.complete({ answer: 'Shall I start?', durationMs: 5, isAborted: false, turnId: 't1', reason: 'answer' })
  const first = fileOf(files)?.['since']

  await clock.advance(2 * 60_000)
  await $.turn.complete({ answer: 'And the export too?', durationMs: 5, isAborted: false, turnId: 't2', reason: 'answer' })

  expect(fileOf(files)?.['since']).not.toBe(first)
  expect(fileOf(files)?.['answer']).toBe('And the export too?')
})

test('a file that stays the same is written again after five minutes, so one removed comes back', async ($, on) => {
  // Covers: B334
  const files: Files = new Map()
  const fake = new FakeM2b()
  const said: { state: State | null } = { state: { status: 'waiting', waitingFor: 'permission prompt' } }
  if (!answersInfo($, on, said)) {
    return
  }
  const { clock } = await start($, on, fake, {}, files)
  await clock.advance(LOOK_EVERY_MS)
  files.delete(FILE)

  await clock.advance(REWRITE_AFTER_MS)

  expect(fileOf(files)?.['status']).toBe('waiting')
})
