import { expect, test } from 'claude-code/testing'
import type { Engine } from 'claude-code/testing'

import { beginRadar, fillRadar, forgetRadarUnless, heldRadar, holdsRadar } from '../../hooks/radar-tab'
import { FakeM2b, linesAt, pane, pressTab, start, viewButtons } from './harness'

const PANE = 'm2b'
const UNDO_MS = 5_000
const FIELD = 'radar:outcome'
const OFFER = 'promise-0a1b2c3d4e5f'
const SIGN_OFF = 'ask-1a2b3c4d5e6f'
const INVOICE = 'wait-2a3b4c5d6e7f'

function entry(id: string, kind: string, who: string, text: string, day: Record<string, string> = {}) {
  return { id, kind, who, text, due: null, follow_up: null, ...day, quotes: [], not_checked: [] }
}

/** A radar with one entry in each list, a session that waits and two pull requests. */
function aRadar(): FakeM2b {
  const fake = new FakeM2b()
  fake.radarView = {
    topics: [
      {
        topic: 'Acme portal',
        promise: [entry(OFFER, 'promise', 'Dana', 'Send the offer', { due: '2030-03-08' })],
        ask: [entry(SIGN_OFF, 'ask', 'Kim Lee', 'Sign off the export')],
        wait: [],
        sessions: [
          { session: '0f6a3c1e-5b7d', folder: '/home/alex/acme-portal', status: 'waiting', waiting_for: 'permission prompt', minutes: 3, question: null },
        ],
        pull_requests: {
          review_requested: [{ repository: 'acme/portal', number: 12, title: 'Add the CSV export', url: '', author: 'dana', updated: null, draft: false }],
          authored: [],
        },
      },
      {
        topic: null,
        promise: [],
        ask: [],
        wait: [entry(INVOICE, 'wait', 'Sam', 'The invoice for the shed', { follow_up: '2030-03-01' })],
        sessions: [],
        pull_requests: { review_requested: [], authored: [] },
      },
    ],
    not_read: [{ source: 'mail', reason: 'never checked' }],
  }
  return fake
}

async function radarView($: Engine, columns = 80) {
  await $.command.run({
    command: 'm2b-pane',
    args: '',
    origin: { kind: 'composer' },
    presentation: { isFullscreen: false, columns: 100 },
  })
  const ui = await $.ui.mount({ ...pane(PANE, columns), surface: 'terminal' })
  await pressTab(ui, 'radar')
  return ui
}

type Pane = Awaited<ReturnType<typeof radarView>>

async function typeOutcome(ui: Pane, text: string): Promise<void> {
  await ui.input({ key: FIELD, text, kind: 'change' })
  await ui.input({ key: FIELD, text })
}

test('the tab draws the three lists from m2b radar --json: entries with close, sessions and pull requests without, then the sources not read', async ($, on) => {
  // Covers: B344
  const fake = aRadar()
  await start($, on, fake)
  const ui = await radarView($)

  expect(fake.calls.filter(call => call[0] === 'radar')).toEqual([['radar', '--json']])
  expect(await linesAt(ui, 'part:radar:promise')).toEqual(['You promised', 'Dana: Send the offer due 2030-03-08 · Acme portal [close]'])
  expect(await linesAt(ui, 'part:radar:ask')).toEqual([
    'Waits on you',
    'Kim Lee: Sign off the export Acme portal [close]',
    'session acme-portal: waits on permission prompt Acme portal',
    'pull request acme/portal#12 Add the CSV export: waits on your review Acme portal',
  ])
  expect(await linesAt(ui, 'part:radar:wait')).toEqual(['You wait on', 'Sam: The invoice for the shed follow up 2030-03-01 [close]'])
  expect(await linesAt(ui, 'part:radar:not-read')).toEqual(['Not read', 'mail: never checked'])
  expect(await viewButtons(ui)).toEqual([`close:${OFFER}`, `close:${SIGN_OFF}`, `close:${INVOICE}`])
  await ui.unmount()
})

test('a waiting session shows the end of its question, as the core does, and a draft pull request says so', async ($, on) => {
  // Covers: B344
  const fake = new FakeM2b()
  const question = `Earlier today: ${'the gallery is done and the old photos are resized; '.repeat(4)}shall I push?`
  fake.radarView = {
    topics: [
      {
        topic: null,
        promise: [],
        ask: [],
        wait: [],
        sessions: [{ session: '1a2b3c4d', folder: '/home/alex/garden-site', status: 'idle', waiting_for: null, minutes: 0, question }],
        pull_requests: {
          review_requested: [],
          authored: [{ repository: 'alex/garden-site', number: 7, title: 'Fix the gallery', url: '', author: 'alex', updated: null, draft: true }],
        },
      },
    ],
    not_read: [],
  }
  await start($, on, fake)
  const ui = await radarView($)

  expect((await linesAt(ui, 'part:radar:ask'))?.join(' ')).toContain(`asked: "${question.slice(-120)}"`)
  expect((await linesAt(ui, 'part:radar:ask'))?.join(' ')).not.toContain('Earlier today')
  expect(await linesAt(ui, 'part:radar:wait')).toEqual(['You wait on', 'pull request alex/garden-site#7 Fix the gallery: your pull request, open, draft'])
  await ui.unmount()
})

test('a pressed row draws who and what as plain text, whatever the entry holds', async ($, on) => {
  // Covers: B344
  const fake = aRadar()
  const promise = fake.radarView.topics[0]?.['promise'] as { who: string }[]
  promise[0] = { ...promise[0], who: 'Dana\u001b[31m' } as { who: string }
  await start($, on, fake)
  const ui = await radarView($)
  await ui.press({ key: `close:${OFFER}` })

  await typeOutcome(ui, 'sent on Thursday')

  expect(await linesAt(ui, `radar:${OFFER}`)).toEqual(['[undo] closing', 'Dana: Send the offer'])
  await ui.unmount()
})

test('close opens the field outcome; Enter closes the entry after five seconds of undo, as the owner, and the tab reads the radar again', async ($, on) => {
  // Covers: B344
  const fake = aRadar()
  const { clock } = await start($, on, fake)
  const ui = await radarView($)

  await ui.press({ key: `close:${OFFER}` })
  expect((await ui.find({ key: FIELD }))?.props).toMatchObject({ value: '', submitLabel: 'close' })
  expect(await viewButtons(ui)).toEqual([`cancel:${OFFER}`, `close:${SIGN_OFF}`, `close:${INVOICE}`])

  await typeOutcome(ui, 'sent on Thursday')

  expect(await linesAt(ui, `radar:${OFFER}`)).toEqual(['[undo] closing', 'Dana: Send the offer'])
  await clock.advance(UNDO_MS - 1)
  expect(fake.radarCloses).toEqual([])
  await clock.advance(2)

  expect(fake.radarCloses).toEqual([{ args: ['radar', 'close', OFFER, '--outcome=sent on Thursday'], env: { CLAUDECODE: '' } }])
  expect(await linesAt(ui, 'part:radar:promise')).toBeNull()
  expect(await ui.find({ key: FIELD })).toBeUndefined()
  await ui.unmount()
})

test('undo gives the typed words back into the field and closes nothing', async ($, on) => {
  // Covers: B344
  const fake = aRadar()
  const { clock } = await start($, on, fake)
  const ui = await radarView($)
  await ui.press({ key: `close:${OFFER}` })
  await typeOutcome(ui, 'sent on Thursday')

  await ui.press({ key: `undo:${OFFER}` })
  await clock.advance(10_000)

  expect(fake.radarCloses).toEqual([])
  expect((await ui.find({ key: FIELD }))?.props['value']).toBe('sent on Thursday')
  await ui.unmount()
})

test('an outcome of blanks closes nothing, and cancel closes the field', async ($, on) => {
  // Covers: B344
  const fake = aRadar()
  const { clock } = await start($, on, fake)
  const ui = await radarView($)
  await ui.press({ key: `close:${OFFER}` })

  await typeOutcome(ui, '   ')
  await clock.advance(10_000)
  expect(fake.radarCloses).toEqual([])

  await ui.press({ key: `cancel:${OFFER}` })
  expect(await ui.find({ key: FIELD })).toBeUndefined()
  await ui.unmount()
})

test('a close the core refuses leaves the row and says why below it', async ($, on) => {
  // Covers: B344
  const fake = aRadar()
  fake.radarCloseFails = 'the store is not writable on this machine'
  const { clock } = await start($, on, fake)
  const ui = await radarView($)
  await ui.press({ key: `close:${OFFER}` })
  await typeOutcome(ui, 'sent on Thursday')

  await clock.advance(UNDO_MS + 1)

  expect(await linesAt(ui, `radar:${OFFER}`)).toEqual([
    'Dana: Send the offer due 2030-03-08 · Acme portal [cancel]',
    'outcome: sent on Thursday',
    'm2b could not close it: the store is not writable on this machine',
  ])
  await ui.unmount()
})

test('an entry another session closed meanwhile is not written', async ($, on) => {
  // Covers: B344
  const fake = aRadar()
  const { clock } = await start($, on, fake)
  const ui = await radarView($)
  await ui.press({ key: `close:${OFFER}` })
  await typeOutcome(ui, 'sent on Thursday')
  fake.closeOnRadar(OFFER)

  await clock.advance(UNDO_MS + 1)

  expect(fake.radarCloses).toEqual([])
  expect((await linesAt(ui, `radar:${OFFER}`))?.at(-1)).toBe('m2b could not close it: it is no longer open on the radar; nothing was written')
  await ui.unmount()
})

test('a radar that cannot be read, or reads as something else, says so; nothing open says that', async ($, on) => {
  // Covers: B344
  const fake = new FakeM2b()
  fake.radarViewFails = 'the store is not downloaded'
  await start($, on, fake)
  let ui = await radarView($)
  expect(await linesAt(ui, 'part:radar')).toEqual(['Open', 'm2b could not read the radar: the store is not downloaded'])
  await ui.unmount()

  fake.radarViewFails = null
  fake.radarViewPrints = '{"topics": "none"}'
  ui = await radarView($)
  expect(await linesAt(ui, 'part:radar')).toEqual(['Open', 'm2b could not read the radar: m2b answered something other than the radar'])
  await ui.unmount()

  fake.radarViewPrints = null
  ui = await radarView($)
  expect(await linesAt(ui, 'part:radar')).toEqual(['Open', 'Nothing open on the radar.'])
  await ui.unmount()
})

test('who and what are dropped the moment the pane turns away, to any other view or another opening', () => {
  // Covers: B344
  for (const other of [
    null,
    { kind: 'review' },
    { kind: 'tasks', press: 'p1', drawn: 0 },
    { kind: 'facts', press: 'p1', drawn: 0 },
    { kind: 'radar', press: 'p2', drawn: 0 },
  ] as const) {
    beginRadar('p1')
    fillRadar('p1', { state: 'read', lists: { promise: [], ask: [], wait: [] }, notRead: [] })
    expect(holdsRadar()).toBe(true)

    forgetRadarUnless(other)

    expect(holdsRadar()).toBe(false)
    expect(heldRadar('p1')).toEqual({ state: 'reading' })
  }
})
