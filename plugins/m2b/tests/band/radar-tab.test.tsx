import { expect, test } from 'claude-code/testing'
import type { Engine } from 'claude-code/testing'

import { beginRadar, fillRadar, forgetRadarUnless, heldRadar, holdsRadar } from '../../hooks/radar-tab'
import { FakeM2b, inView, linesAt, pane, pressTab, shownText, start, viewButtons } from './harness'

const PANE = 'm2b'
const UNDO_MS = 5_000
const FIELD = 'radar:outcome'
const OFFER = 'promise-0a1b2c3d4e5f'
const SIGN_OFF = 'ask-1a2b3c4d5e6f'
const INVOICE = 'wait-2a3b4c5d6e7f'
const PORTAL_PULL = 'https://github.com/acme/portal/pull/12'

function entry(id: string, kind: string, who: string, text: string, more: Record<string, string> = {}) {
  return { id, kind, who, text, source: 'session', due: null, follow_up: null, ...more, quotes: [], not_checked: [] }
}

/** A radar with one entry in each list, a session that waits and two pull requests. */
function aRadar(): FakeM2b {
  const fake = new FakeM2b()
  fake.radarView = {
    topics: [
      {
        topic: 'Acme portal',
        promise: [entry(OFFER, 'promise', 'Dana', 'Send the offer', { due: '2030-03-08', source: 'chat' })],
        ask: [entry(SIGN_OFF, 'ask', 'Kim Lee', 'Sign off the export', { source: 'mail' })],
        wait: [],
        sessions: [
          { session: '0f6a3c1e-5b7d', folder: '/home/alex/acme-portal', status: 'waiting', waiting_for: 'permission prompt', minutes: 3, question: null },
        ],
        pull_requests: {
          review_requested: [
            { repository: 'acme/portal', number: 12, title: 'Add the CSV export', url: PORTAL_PULL, author: 'dana', updated: null, draft: false },
          ],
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

test('the tab draws the three lists from m2b radar --json: each row its title, then where it comes from below; entries with close, sessions and pull requests under a line of their own, then the sources not read', async ($, on) => {
  // Covers: B344
  const fake = aRadar()
  await start($, on, fake)
  const ui = await radarView($)

  expect(fake.calls.filter(call => call[0] === 'radar')).toEqual([['radar', '--json']])
  expect(await linesAt(ui, 'part:radar:promise')).toEqual(['You promised', 'Dana: Send the offer [close]', 'due 2030-03-08 · Acme portal · chat'])
  expect(await linesAt(ui, 'part:radar:ask')).toEqual([
    'Waits on you',
    'Kim Lee: Sign off the export [close]',
    'Acme portal · mail',
    'Sessions',
    'acme-portal: waits on permission prompt',
    'Acme portal',
    'Pull requests',
    'Add the CSV export',
    'portal#12 · by dana · Acme portal',
  ])
  expect(await linesAt(ui, 'part:radar:wait')).toEqual(['You wait on', 'Sam: The invoice for the shed [close]', 'follow up 2030-03-01 · session'])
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

  expect((await linesAt(ui, 'part:radar:ask'))?.join(' ')).toContain(`garden-site: asked "${question.slice(-120)}"`)
  expect((await linesAt(ui, 'part:radar:ask'))?.join(' ')).not.toContain('Earlier today')
  expect(await linesAt(ui, 'part:radar:wait')).toEqual(['You wait on', 'Pull requests', 'Fix the gallery', 'garden-site#7 · draft'])
  await ui.unmount()
})

test('a title stands out and where it comes from steps back, below it and indented, at 36 and at 24 columns', async ($, on) => {
  // Covers: B344
  await start($, on, aRadar())
  for (const columns of [36, 24]) {
    const ui = await radarView($, columns)
    const drawn = await inView(ui, 'Text')
    const textOf = (words: string) => drawn.find(found => shownText(found).trim() === words)

    for (const title of ['Dana: Send the offer', 'acme-portal: waits on permission prompt', 'Add the CSV export']) {
      expect(textOf(title)?.props).toMatchObject({ weight: 'bold', wrap: 'wrap' })
    }
    for (const origin of ['due 2030-03-08 · Acme portal · chat', 'Acme portal', 'portal#12 · by dana · Acme portal']) {
      expect(textOf(origin)?.props).toMatchObject({ dimColor: true, wrap: 'wrap' })
    }
    for (const heading of ['Sessions', 'Pull requests']) {
      expect(textOf(heading)?.props).toMatchObject({ dimColor: true })
    }
    for (const key of [`origin:${OFFER}`, 'origin:session:0f6a3c1e-5b7d', 'origin:pull:acme/portal#12']) {
      expect((await ui.find({ key }))?.props['paddingLeft']).toBe(2)
    }
    expect(drawn.map(found => shownText(found)).join(' ')).not.toMatch(/pull request |your pull request|acme\//)
    await ui.unmount()
  }
})

/** The links the view draws, by the text they stand on and where they lead. */
async function links(ui: Pane): Promise<{ text: string; href: unknown }[]> {
  return (await ui.findAll({})).filter(found => found.type === 'Link').map(found => ({ text: shownText(found).trim(), href: found.props['href'] }))
}

test("a pull request's title is a link to it, with the address gh gave", async ($, on) => {
  // Covers: B351
  await start($, on, aRadar())
  const ui = await radarView($)

  expect(await links(ui)).toEqual([{ text: 'Add the CSV export', href: PORTAL_PULL }])
  expect(await linesAt(ui, 'radar:pull:acme/portal#12')).toEqual(['Add the CSV export', 'portal#12 · by dana · Acme portal'])
  await ui.unmount()
})

test('a pull request without an https address has its title as plain text, no link', async ($, on) => {
  // Covers: B351
  const fake = new FakeM2b()
  const pull = (number: number, url: unknown) => ({ repository: 'alex/garden-site', number, title: `Change ${number}`, url, author: 'alex', updated: null, draft: false })
  fake.radarView = {
    topics: [
      {
        topic: null,
        promise: [],
        ask: [],
        wait: [],
        sessions: [],
        pull_requests: {
          review_requested: [],
          authored: [pull(1, ''), pull(2, 'http://github.com/alex/garden-site/pull/2'), pull(3, 'javascript:alert(1)'), pull(4, null), pull(5, ' https://github.com/x')],
        },
      },
    ],
    not_read: [],
  }
  await start($, on, fake)
  const ui = await radarView($)

  expect(await links(ui)).toEqual([])
  expect(await linesAt(ui, 'part:radar:wait')).toContain('Change 3')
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
    'Dana: Send the offer [cancel]',
    'due 2030-03-08 · Acme portal · chat',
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
