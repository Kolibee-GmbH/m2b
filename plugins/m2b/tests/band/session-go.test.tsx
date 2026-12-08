import { expect, test } from 'claude-code/testing'
import type { Engine } from 'claude-code/testing'

import { styleOf } from '../../hooks/look'
import { FakeM2b, SESSION_ID, buttonsAt, linesAt, lookOf, pane, pressTab, start } from './harness'

const PANE = 'm2b'
const ASK = 'part:radar:ask'
const IN_HERDR = { HERDR_PANE_ID: 'w1-1' }
const EXPORT = '2b3c4d5e-6f70'
const GARDEN = '3c4d5e6f-7081'
const SHED = '4d5e6f70-8192'
const GO_EXPORT = `radar:session-go:${EXPORT}`
const GO_SHED = `radar:session-go:${SHED}`
const GO_LINE = '[go] to its pane'

function waiting(session: string, folder: string, pane: string | null) {
  return { session, folder, status: 'waiting', waiting_for: 'input needed', minutes: 2, question: null, pane }
}

/**
 * A radar with three sessions that wait: one in herdr, one outside it, and this session itself,
 * which the core lists like any other.
 */
function aRadar(): FakeM2b {
  const fake = new FakeM2b()
  fake.radarView = {
    topics: [
      {
        topic: null,
        promise: [],
        ask: [],
        wait: [],
        sessions: [
          waiting(EXPORT, '/home/alex/acme-export', 'w3-2'),
          waiting(GARDEN, '/home/alex/garden-site', null),
          waiting(SHED, '/home/alex/shed-plans', 'w4-1'),
          waiting(SESSION_ID, '/home/alex/notes', 'w1-1'),
        ],
        pull_requests: { review_requested: [], authored: [] },
      },
    ],
    not_read: [],
  }
  return fake
}

async function cockpitTab($: Engine) {
  await $.command.run({ command: 'm2b-pane', args: '', origin: { kind: 'composer' }, presentation: { isFullscreen: false, columns: 100 } })
  const ui = await $.ui.mount({ ...pane(PANE), surface: 'terminal' })
  await pressTab(ui, 'cockpit')
  return ui
}

function goes(fake: FakeM2b): string[][] {
  return fake.calls.filter(call => call[0] === 'cockpit')
}

test('in herdr a waiting session that runs in a pane has go; one outside herdr and this session itself have none', async ($, on) => {
  // Covers: B405
  const fake = aRadar()
  await start($, on, fake, IN_HERDR)
  const ui = await cockpitTab($)

  expect(await linesAt(ui, ASK)).toEqual([
    'Waits on you',
    'Sessions',
    'acme-export: waits on input needed',
    GO_LINE,
    'garden-site: waits on input needed',
    'shed-plans: waits on input needed',
    GO_LINE,
    'notes: waits on input needed',
  ])
  expect((await buttonsAt(ui, ASK)).map(button => button.key)).toEqual([GO_EXPORT, GO_SHED])
  expect(goes(fake)).toEqual([])
  await ui.unmount()
})

test("a row with this session's own pane has no go: after /clear the id is new and the pane the same", async ($, on) => {
  // Covers: B405
  const fake = aRadar()
  await start($, on, fake, { HERDR_PANE_ID: 'w3-2' })
  const ui = await cockpitTab($)

  expect((await buttonsAt(ui, ASK)).map(button => button.key)).toEqual([GO_SHED])
  await ui.unmount()
})

test('outside herdr no session has go: the jump needs herdr', async ($, on) => {
  // Covers: B405
  await start($, on, aRadar())
  const ui = await cockpitTab($)

  expect(await buttonsAt(ui, ASK)).toEqual([])
  await ui.unmount()
})

test('go runs m2b cockpit go --session and says below the row what came of it: quiet where it went, in the trouble color where it did not', async ($, on) => {
  // Covers: B405
  const fake = aRadar()
  fake.cockpitGo = { state: 'focused', message: 'Went to the session.', folder: '/home/alex/acme-export', pane: 'w3-2' }
  const { clock } = await start($, on, fake, IN_HERDR)
  const ui = await cockpitTab($)

  await ui.press({ key: GO_EXPORT })
  await clock.advance(1)

  expect(goes(fake)).toEqual([['cockpit', 'go', `--session=${EXPORT}`, '--json']])
  expect((await linesAt(ui, ASK))?.slice(2, 5)).toEqual(['acme-export: waits on input needed', GO_LINE, 'Went to the session.'])
  expect((await lookOf(ui, 'Went to the session.'))?.color).toBe(styleOf('quiet').color)

  for (const state of ['no_pane', 'failed', 'no_herdr']) {
    const message = `That session cannot be reached (${state}).`
    fake.cockpitGo = { state, message, folder: '/home/alex/acme-export', pane: null }
    await ui.press({ key: GO_EXPORT })
    await clock.advance(1)
    expect((await linesAt(ui, ASK))?.slice(4, 5)).toEqual([message])
    expect((await lookOf(ui, message))?.color).toBe(styleOf('trouble').color)
  }
  await ui.unmount()
})

test('one jump at a time: while it runs its row says so and no other row has go', async ($, on) => {
  // Covers: B405
  const fake = aRadar()
  fake.cockpitGo = { state: 'focused', message: 'Went to the session.', folder: '/home/alex/acme-export', pane: 'w3-2' }
  fake.delayMs = args => (args[0] === 'cockpit' ? 4_000 : 0)
  const { clock } = await start($, on, fake, IN_HERDR)
  const ui = await cockpitTab($)

  void ui.press({ key: GO_EXPORT })
  await clock.advance(1)
  expect((await linesAt(ui, ASK))?.slice(2, 4)).toEqual(['acme-export: waits on input needed', 'going to the session…'])
  expect(await buttonsAt(ui, ASK)).toEqual([])
  await clock.advance(4_000)

  expect(goes(fake)).toEqual([['cockpit', 'go', `--session=${EXPORT}`, '--json']])
  expect((await buttonsAt(ui, ASK)).map(button => button.key)).toEqual([GO_EXPORT, GO_SHED])
  expect((await linesAt(ui, ASK))?.slice(3, 5)).toEqual([GO_LINE, 'Went to the session.'])
  await ui.unmount()
})

test('a jump the core could not run says so below the row in the trouble color', async ($, on) => {
  // Covers: B405
  const fake = aRadar()
  fake.cockpitGoFails = 'not set up: no machine config'
  const { clock } = await start($, on, fake, IN_HERDR)
  const ui = await cockpitTab($)

  await ui.press({ key: GO_EXPORT })
  await clock.advance(1)

  expect((await linesAt(ui, ASK))?.slice(4, 5)).toEqual(['not gone: not set up: no machine config'])
  expect((await lookOf(ui, 'not gone: not set up: no machine config'))?.color).toBe(styleOf('trouble').color)
  await ui.unmount()
})
