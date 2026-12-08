import { expect, test } from 'claude-code/testing'
import type { CommandRunResult } from 'claude-code'
import type { Engine } from 'claude-code/testing'

import { styleOf } from '../../hooks/look'
import { BAND, FakeM2b, HOME, OPEN, buttonsAt, isTheOverview, linesAt, lookOf, pane, pressTab, shownParts, shownTab, start, texts } from './harness'

const PANE = 'm2b'
const COCKPIT = 'part:radar:cockpit'
const FILLS = 'part:radar:fills'
const GO = 'radar:cockpit-go'
const IN_HERDR = { HERDR_PANE_ID: 'w1-2' }
const FOLDER = `${HOME}/Cockpit`
const GO_LINE = '[go] to the session in ~/Cockpit'
const FOLDER_UNSET =
  'Your Cockpit folder is the folder you manage your day from: a session there opens the pane on this tab and is given every entry of your radar, and in herdr go takes you to it. Take no project\'s folder. None is set.'
const THIS_FOLDER = 'radar:cockpit-folder'
const THIS_FOLDER_LINE = '[this folder] ~/Cockpit'
const FOLDER_SET_HERE = '✓ Your Cockpit folder is ~/Cockpit.'
const UNDO_MS = 5_000
const FOLDER_COMMAND = 'Set it in a terminal of your own: m2b config set cockpit.folder <folder>'
const FOLDER_SET = '✓ go takes you to the session in ~/Cockpit.'
const ALL_SET = { add: true, sweep: 'daily' }
const FULLSCREEN = { columns: 160, rows: 50, isFullscreen: true }

/** A machine config with the radar's steps `radar` names and, where given, `cockpit.folder`. */
function config(folder: string | null, radar: Record<string, unknown> = ALL_SET): string {
  return JSON.stringify({ version: 1, radar, ...(folder === null ? {} : { cockpit: { folder } }) })
}

/** A radar with one source a sweep reads, so that only the Cockpit folder can be a missing step. */
function aRadar(folder: string | null): FakeM2b {
  const fake = new FakeM2b()
  fake.machineConfigText = config(folder)
  fake.radarView = {
    topics: [],
    not_read: [],
    sources: [{ slug: 'mail', name: 'Mail', read_until: null, more: 0, failed: null, off: false, refused: null, gaps: [] }],
  }
  return fake
}

async function cockpitTab($: Engine) {
  await $.command.run({ command: 'm2b-pane', args: '', origin: { kind: 'composer' }, presentation: { isFullscreen: false, columns: 100 } })
  const ui = await $.ui.mount({ ...pane(PANE), surface: 'terminal' })
  await pressTab(ui, 'cockpit')
  return ui
}

function typed($: Engine, args = ''): Promise<CommandRunResult> {
  return $.command.run({ command: 'cockpit', args, origin: { kind: 'composer' }, presentation: { isFullscreen: false, columns: 100 } })
}

function goes(fake: FakeM2b): string[][] {
  return fake.calls.filter(call => call[0] === 'cockpit')
}

test('in herdr, with cockpit.folder set, the Cockpit leads the tab with go to the session in that folder', async ($, on) => {
  // Covers: B391
  const fake = aRadar('~/Cockpit')
  await start($, on, fake, IN_HERDR)
  const ui = await cockpitTab($)

  expect((await shownParts(ui)).map(part => part.key)[0]).toBe('radar:cockpit')
  expect(await linesAt(ui, COCKPIT)).toEqual(['Your Cockpit', GO_LINE])
  expect((await buttonsAt(ui, COCKPIT)).map(button => button.label)).toEqual(['go'])
  expect(goes(fake)).toEqual([])
  await ui.unmount()
})

test('go runs m2b cockpit go and says below it what came of the jump: quiet where it went, in the trouble color where something stands in the way', async ($, on) => {
  // Covers: B391
  const fake = aRadar(FOLDER)
  const { clock } = await start($, on, fake, IN_HERDR)
  const ui = await cockpitTab($)

  await ui.press({ key: GO })
  await clock.advance(1)

  expect(goes(fake)).toEqual([['cockpit', 'go', '--json', '--via', 'tab']])
  expect(await linesAt(ui, COCKPIT)).toEqual(['Your Cockpit', GO_LINE, 'Went to the Cockpit.'])
  expect((await lookOf(ui, 'Went to the Cockpit.'))?.color).toBe(styleOf('quiet').color)

  const waits = 'Claude Code asks whether to trust ~/Cockpit: answer it in the workspace Cockpit.'
  for (const state of ['trust', 'failed', 'busy']) {
    fake.cockpitGo = { state, message: `${waits} (${state})`, folder: FOLDER, pane: 'w2-1' }
    await ui.press({ key: GO })
    await clock.advance(1)
    expect((await linesAt(ui, COCKPIT))?.slice(-1)).toEqual([`${waits} (${state})`])
    expect((await lookOf(ui, `${waits} (${state})`))?.color).toBe(styleOf('trouble').color)
  }
  await ui.unmount()
})

test('one press at a time: while a jump runs the line says so and a second press starts none', async ($, on) => {
  // Covers: B391
  const fake = aRadar(FOLDER)
  fake.delayMs = args => (args[0] === 'cockpit' ? 4_000 : 0)
  const { clock } = await start($, on, fake, IN_HERDR)
  const ui = await cockpitTab($)

  void ui.press({ key: GO })
  await clock.advance(1)
  expect(await linesAt(ui, COCKPIT)).toEqual(['Your Cockpit', 'going to ~/Cockpit…'])
  expect(await buttonsAt(ui, COCKPIT)).toEqual([])
  await clock.advance(4_000)

  expect(goes(fake)).toEqual([['cockpit', 'go', '--json', '--via', 'tab']])
  expect(await linesAt(ui, COCKPIT)).toEqual(['Your Cockpit', GO_LINE, 'Went to the Cockpit.'])
  await ui.unmount()
})

test('a jump the core could not run, or answered in another shape, says so in the trouble color', async ($, on) => {
  // Covers: B391
  const fake = aRadar(FOLDER)
  fake.cockpitGoFails = 'not set up: no machine config'
  const { clock } = await start($, on, fake, IN_HERDR)
  const ui = await cockpitTab($)

  await ui.press({ key: GO })
  await clock.advance(1)
  expect((await linesAt(ui, COCKPIT))?.slice(-1)).toEqual(['not gone: not set up: no machine config'])
  expect((await lookOf(ui, 'not gone: not set up: no machine config'))?.color).toBe(styleOf('trouble').color)

  fake.cockpitGoFails = null
  fake.cockpitGo = { went: true }
  await ui.press({ key: GO })
  await clock.advance(1)
  expect((await linesAt(ui, COCKPIT))?.slice(-1)).toEqual(['not gone: m2b answered something other than the jump'])
  await ui.unmount()
})

test('outside herdr the Cockpit names its folder and that the jump to it needs herdr, with no go', async ($, on) => {
  // Covers: B391
  const fake = aRadar(FOLDER)
  await start($, on, fake)
  const ui = await cockpitTab($)

  expect(await linesAt(ui, COCKPIT)).toEqual(['Your Cockpit', '~/Cockpit: the jump to it needs herdr.'])
  expect(await buttonsAt(ui, COCKPIT)).toEqual([])
  await ui.unmount()
})

test('the Cockpit stands while the radar is read and where its read fails: the jump needs no radar', async ($, on) => {
  // Covers: B391
  const fake = aRadar(FOLDER)
  fake.radarViewFails = 'gh timed out'
  await start($, on, fake, IN_HERDR)
  const ui = await cockpitTab($)

  expect((await shownParts(ui)).map(part => part.key)).toEqual(['radar:cockpit', 'radar'])
  expect(await linesAt(ui, COCKPIT)).toEqual(['Your Cockpit', GO_LINE])
  await ui.unmount()
})

test('the folder is read as the core reads it: doubled slashes and ./ fold, as the session folder it is compared with', async ($, on) => {
  // Covers: B391, B394
  const fake = aRadar(null)
  fake.root = `${HOME}//Cockpit/./`
  fake.machineConfigText = config('~//home/alex/./Cockpit//')
  const { clock } = await start($, on, fake)

  const band = await $.ui.mount({ ...BAND, surface: 'terminal', viewport: FULLSCREEN })
  await clock.advance(1)
  const ui = await $.ui.mount({ ...pane(PANE), surface: 'terminal' })
  await clock.advance(1)

  expect(await shownTab(ui)).toBe('cockpit')
  expect(await linesAt(ui, COCKPIT)).toEqual(['Your Cockpit', '~/Cockpit: the jump to it needs herdr.'])
  await ui.unmount()
  await band.unmount()
})

test('a folder outside the home folder is named whole; without cockpit.folder there is no Cockpit part', async ($, on) => {
  // Covers: B391
  const fake = aRadar('/srv/office/')
  await start($, on, fake, IN_HERDR)
  const ui = await cockpitTab($)
  expect(await linesAt(ui, COCKPIT)).toEqual(['Your Cockpit', '[go] to the session in /srv/office'])

  fake.machineConfigText = config(null)
  await pressTab(ui, 'cockpit')
  expect(await linesAt(ui, COCKPIT)).toBeNull()
  await ui.unmount()
})

test('in herdr, How the radar fills names the Cockpit folder as its last step: this folder with the session\'s folder while none is set, set with a check mark while another step is', async ($, on) => {
  // Covers: B392
  const fake = aRadar(null)
  fake.root = FOLDER
  await start($, on, fake, IN_HERDR)
  const ui = await cockpitTab($)

  expect(await linesAt(ui, FILLS)).toEqual([
    'How the radar fills',
    '✓ Sessions add to the radar.',
    '✓ A sweep reads the 1 source radar/sources.md names.',
    '✓ A sweep reads them once a day, at a session start.',
    FOLDER_UNSET,
    THIS_FOLDER_LINE,
  ])

  fake.machineConfigText = config('~/Cockpit', { sweep: 'daily' })
  await pressTab(ui, 'cockpit')
  expect((await linesAt(ui, FILLS))?.slice(-1)).toEqual([FOLDER_SET])

  fake.machineConfigText = config('~/Cockpit')
  await pressTab(ui, 'cockpit')
  expect(await linesAt(ui, FILLS)).toBeNull()
  await ui.unmount()
})

test('outside herdr the Cockpit folder is a step too: a session there opens the pane on the Cockpit', async ($, on) => {
  // Covers: B392
  const fake = aRadar(null)
  fake.root = FOLDER
  await start($, on, fake)
  const ui = await cockpitTab($)

  expect((await linesAt(ui, FILLS))?.slice(-2)).toEqual([FOLDER_UNSET, THIS_FOLDER_LINE])

  fake.machineConfigText = config('~/Cockpit', { sweep: 'daily' })
  await pressTab(ui, 'cockpit')
  expect((await linesAt(ui, FILLS))?.slice(-1)).toEqual([FOLDER_SET_HERE])
  await ui.unmount()
})

test('this folder sets cockpit.folder to the session\'s folder after the undo window, as a session\'s call; undo writes nothing, and once set the part goes', async ($, on) => {
  // Covers: B414
  const fake = aRadar(null)
  fake.root = `${FOLDER}/`
  const { clock } = await start($, on, fake)
  const ui = await cockpitTab($)

  await ui.press({ key: THIS_FOLDER })
  expect((await linesAt(ui, FILLS))?.slice(-2)).toEqual([FOLDER_UNSET, '[undo] setting the Cockpit folder'])
  await ui.press({ key: `undo:${THIS_FOLDER}` })
  await clock.advance(UNDO_MS + 1)
  expect(fake.configSets).toEqual([])
  expect((await linesAt(ui, FILLS))?.slice(-1)).toEqual([THIS_FOLDER_LINE])

  await ui.press({ key: THIS_FOLDER })
  await clock.advance(UNDO_MS + 1)

  expect(fake.configSets).toEqual([{ args: ['--', 'cockpit.folder', FOLDER], env: { CLAUDECODE: '1' } }])
  expect(await linesAt(ui, FILLS)).toBeNull()
  expect(await linesAt(ui, COCKPIT)).toEqual(['Your Cockpit', '~/Cockpit: the jump to it needs herdr.'])
  await ui.unmount()
})

test('one change of the machine config at a time: this folder starts nothing while daily waits; a turn of the pane away while it waits writes nothing', async ($, on) => {
  // Covers: B414
  const fake = aRadar(null)
  fake.root = FOLDER
  fake.machineConfigText = config(null, { add: true })
  const { clock } = await start($, on, fake)
  const ui = await cockpitTab($)

  await ui.press({ key: 'radar:sweep-daily' })
  await ui.press({ key: THIS_FOLDER })
  await clock.advance(UNDO_MS + 1)
  expect(fake.configSets).toEqual([])

  await pressTab(ui, 'cockpit')
  await ui.press({ key: THIS_FOLDER })
  await pressTab(ui, 'overview')
  await clock.advance(UNDO_MS + 1)
  expect(fake.configSets).toEqual([])
  await ui.unmount()
})

test('a Cockpit folder the core refuses says why below the button, which stays; a session folder that cannot be read names the command instead', async ($, on) => {
  // Covers: B414
  const fake = aRadar(null)
  fake.root = FOLDER
  fake.configSetFails = 'the machine config is not writable'
  const { clock } = await start($, on, fake)
  const ui = await cockpitTab($)

  await ui.press({ key: THIS_FOLDER })
  await clock.advance(UNDO_MS + 1)

  expect((await linesAt(ui, FILLS))?.slice(-2)).toEqual([THIS_FOLDER_LINE, 'not set: the machine config is not writable'])
  await ui.unmount()
})

test('where the session cannot name its folder, the step names the command that sets it, with no button', async ($, on) => {
  // Covers: B414
  const fake = aRadar(null)
  fake.root = 'not a folder'
  await start($, on, fake)
  const ui = await cockpitTab($)

  expect((await linesAt(ui, FILLS))?.slice(-2)).toEqual([FOLDER_UNSET, FOLDER_COMMAND])
  expect((await buttonsAt(ui, FILLS)).map(button => button.key)).not.toContain(THIS_FOLDER)
  await ui.unmount()
})

test('/cockpit runs m2b cockpit go at once, even mid-turn, and answers with what the core said', async ($, on) => {
  // Covers: B393
  const fake = aRadar(FOLDER)
  const { commands } = await start($, on, fake, IN_HERDR)
  expect(commands.find(command => command.name === 'cockpit')).toMatchObject({ immediate: true })

  const answer = await typed($)

  expect(goes(fake)).toEqual([['cockpit', 'go', '--json', '--via', 'command']])
  expect(answer.text).toBe('Went to the Cockpit.')

  fake.cockpitGo = { state: 'not_set', message: 'No Cockpit folder is set: m2b config set cockpit.folder <folder>', folder: null, pane: null }
  expect((await typed($)).text).toBe('No Cockpit folder is set: m2b config set cockpit.folder <folder>')
  fake.cockpitGoFails = 'not set up: no machine config'
  expect((await typed($)).text).toBe('not gone to the Cockpit: not set up: no machine config')
})

test('/cockpit takes no question yet: text after it is not sent anywhere, and the answer says so', async ($, on) => {
  // Covers: B393
  const fake = aRadar(FOLDER)
  await start($, on, fake, IN_HERDR)

  const answer = await typed($, 'what did Dana say?')

  expect(goes(fake)).toEqual([['cockpit', 'go', '--json', '--via', 'command']])
  expect(answer.text).toBe('Went to the Cockpit. /cockpit takes no question yet: ask it there.')
})

test('a /cockpit of the owner\'s own or of another plugin keeps its name: m2b registers none then', async ($, on) => {
  // Covers: B393
  const fake = aRadar(FOLDER)
  fake.listedCommands = [{ name: 'cockpit', description: 'My morning routine', source: 'user' }]
  const { commands } = await start($, on, fake, IN_HERDR)

  expect(commands.map(command => command.name)).not.toContain('cockpit')
  expect(commands.map(command => command.name)).toContain('m2b-note')

  // Typed, it runs as theirs: m2b neither jumps nor answers.
  const answer = await typed($).catch(() => null)
  expect(goes(fake)).toEqual([])
  expect(answer?.text ?? '').not.toContain('Cockpit.')
})


async function openedByItself($: Engine, clock: { advance: (ms: number) => Promise<void> }) {
  const band = await $.ui.mount({ ...BAND, surface: 'terminal', viewport: FULLSCREEN })
  await clock.advance(1)
  const ui = await $.ui.mount({ ...pane(PANE), surface: 'terminal' })
  await clock.advance(1)
  return { band, ui }
}

test('in the folder of cockpit.folder the pane opens by itself on the Cockpit, without the keyboard, and counts no visit', async ($, on) => {
  // Covers: B394, B397
  const fake = aRadar('~/Cockpit')
  fake.root = `${FOLDER}/`
  const { clock, opened } = await start($, on, fake)

  const { band, ui } = await openedByItself($, clock)

  expect(opened).toEqual([{ id: PANE, title: 'm2b' }])
  expect(await shownTab(ui)).toBe('cockpit')
  // No visit of the owner's: the core is not asked to count the tab opened.
  expect(fake.calls.filter(call => call[0] === 'radar').map(call => call.includes('--opened'))).toEqual([false])
  expect(await linesAt(ui, COCKPIT)).toEqual(['Your Cockpit', '~/Cockpit: the jump to it needs herdr.'])
  await ui.unmount()
  await band.unmount()
})

test('in the folder of cockpit.folder /m2b-pane and the band\'s open lead to the Cockpit, the tab Overview to the Overview, and none counts a visit', async ($, on) => {
  // Covers: B400
  const fake = aRadar('~/Cockpit')
  fake.root = FOLDER
  const { clock } = await start($, on, fake)
  const { band, ui } = await openedByItself($, clock)

  await pressTab(ui, 'overview')
  expect(await shownTab(ui)).toBe('overview')
  expect(isTheOverview(await texts(ui))).toBe(true)

  await band.press({ key: OPEN })
  await clock.advance(1)
  expect(await shownTab(ui)).toBe('cockpit')

  await pressTab(ui, 'overview')
  await $.command.run({ command: 'm2b-pane', args: '', origin: { kind: 'composer' }, presentation: FULLSCREEN })
  await clock.advance(1)
  expect(await shownTab(ui)).toBe('cockpit')
  expect(await linesAt(ui, COCKPIT)).toEqual(['Your Cockpit', '~/Cockpit: the jump to it needs herdr.'])
  // The radar is read behind the pane each time, and never as a visit of the owner's.
  expect(fake.calls.filter(call => call[0] === 'radar').every(call => !call.includes('--opened'))).toBe(true)
  await ui.unmount()
  await band.unmount()
})

test('in the folder of cockpit.folder the Cockpit begins with the field note, what m2b asks and what a sweep asks; elsewhere the tab begins with the Cockpit', async ($, on) => {
  // Covers: B402
  const fake = aRadar('~/Cockpit')
  fake.root = FOLDER
  fake.candidate('c1', 'Remember? Dana prefers tea')
  fake.radarCounts = { asks: 1, promises_due: 0, follow_ups_due: 0, pending: 1 }
  fake.radarView = {
    ...fake.radarView,
    pending: [
      {
        id: 'b1b1b1b1b1b1', kind: 'promise', who: 'Kim Lee', text: 'The slides', source: 'mail', at: '2030-03-02T14:02:00+01:00',
        words: "I'll have the slides to you by Monday", topic: null, due: null, follow_up: null,
        why: "the words stand only in Claude's answer in the sweep", found: '2030-03-02T15:00:00+01:00',
      },
    ],
  }
  const { clock } = await start($, on, fake)
  const { band, ui } = await openedByItself($, clock)
  await clock.advance(1)

  const parts = await shownParts(ui)
  expect(parts.map(one => one.title).slice(0, 3)).toEqual(['m2b asks you', 'A sweep asks you', 'Your Cockpit'])
  expect(parts[0]?.lines).toContain('Remember? Dana prefers tea')
  // The line of others leads to this very tab: it is not drawn here.
  expect((await texts(ui)).some(text => text.startsWith('Others:'))).toBe(false)
  const drawn = (await ui.findAll({})).map(found => found.key ?? '')
  expect(drawn.indexOf('note')).toBeGreaterThanOrEqual(0)
  expect(drawn.indexOf('note')).toBeLessThan(drawn.findIndex(key => key.startsWith('part:')))

  fake.root = `${FOLDER}/notes`
  await pressTab(ui, 'cockpit')
  await clock.advance(1)
  const elsewhere = await shownParts(ui)
  expect(elsewhere[0]?.title).toBe('Your Cockpit')
  expect(elsewhere.map(one => one.title)).not.toContain('m2b asks you')
  await ui.unmount()
  await band.unmount()
})

test('in another folder /m2b-pane and the band\'s open lead to the Overview', async ($, on) => {
  // Covers: B400
  const fake = aRadar(FOLDER)
  fake.root = `${FOLDER}/notes`
  const { clock } = await start($, on, fake)
  const { band, ui } = await openedByItself($, clock)
  await pressTab(ui, 'cockpit')

  await $.command.run({ command: 'm2b-pane', args: '', origin: { kind: 'composer' }, presentation: FULLSCREEN })
  await clock.advance(1)

  expect(await shownTab(ui)).toBe('overview')
  await ui.unmount()
  await band.unmount()
})

test('the session\'s folder is its project root: a cd in the shell to a folder below leaves it in the Cockpit folder', async ($, on) => {
  // Covers: B394
  on('session.cwd', () => ({ value: `${FOLDER}/notes` }))
  const fake = aRadar(FOLDER)
  fake.root = FOLDER
  const { clock } = await start($, on, fake)

  const { band, ui } = await openedByItself($, clock)

  expect(await shownTab(ui)).toBe('cockpit')
  await ui.unmount()
  await band.unmount()
})

test('where Claude Code gives no project root, the folder the session runs in counts', async ($, on) => {
  // Covers: B394
  on('session.cwd', () => ({ value: FOLDER }))
  const fake = aRadar(FOLDER)
  fake.root = null
  const { clock } = await start($, on, fake)

  const { band, ui } = await openedByItself($, clock)

  expect(await shownTab(ui)).toBe('cockpit')
  await ui.unmount()
  await band.unmount()
})

test('in any other folder, a folder below it among them, the pane opens by itself on the Overview', async ($, on) => {
  // Covers: B394
  const fake = aRadar(FOLDER)
  fake.root = `${FOLDER}/notes`
  const { clock } = await start($, on, fake)

  const { band, ui } = await openedByItself($, clock)

  expect(isTheOverview(await texts(ui))).toBe(true)
  expect(goes(fake)).toEqual([])
  await ui.unmount()
  await band.unmount()
})
