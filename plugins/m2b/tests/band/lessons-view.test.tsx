import { expect, test } from 'claude-code/testing'
import type { Engine } from 'claude-code/testing'

import { styleOf } from '../../hooks/look'
import { SHOW_LESSONS_KEY } from '../../hooks/session-view'
import { isMarked, lessonsSummary } from '../../hooks/status-line'
import { FakeM2b, buttonsAt, linesAt, lookOf, partLines, startView, start } from './harness'

const PROOF = 'Run the whole proof only with a reason.'
const ONCE = 'Say it once.'
const AGAIN = 'why the whole proof again'
const UNDO_MS = 5_000

function lessonsStatus(each: Record<string, unknown>[]): Record<string, unknown> {
  return { inbox: { count: 0, evicted: 0 }, run: { state: 'succeeded' }, backends: {}, lessons: { in_every_session: 1, kept_at_source: [], each } }
}

const PROOF_LESSON = { name: 'proof.md', kind: 'knowledge', kept: '2026-11-20', corrected_again: 1, corrected_by: [AGAIN], last_corrected: '2026-03-10', marked: true, for: 'every project', words: [], unless: [], sentence: PROOF }
const ONCE_LESSON = { name: 'once.md', kind: 'knowledge', kept: '2026-11-20', corrected_again: 0, sentence: ONCE }

async function lessonsView($: Engine) {
  const ui = await startView($)
  await ui.press({ key: SHOW_LESSONS_KEY })
  return ui
}

test('a lesson is marked as m2b status judges it, and the Overview counts the marked ones', () => {
  // Covers: B411
  const lesson = { name: 'a.md', kind: 'knowledge', kept: '2026-01-01', correctedAgain: 1 }
  expect(isMarked({ ...lesson, marked: true })).toBe(true)
  expect(isMarked(lesson)).toBe(false)
  expect(lessonsSummary([])).toBeNull()
  expect(lessonsSummary([lesson])).toBe('Lessons: 1 kept, none corrected lately')
  expect(lessonsSummary([lesson, { ...lesson, name: 'b.md', marked: true }])).toBe('Lessons: 1 of 2 corrected lately')
})

test('show turns the pane to the lessons: those marked first, each its sentence, how it does, the words of each correction, with rewrite and drop; a fix has neither', async ($, on) => {
  // Covers: B411
  const fake = new FakeM2b()
  const fix = { name: 'fix-3f2a.json', kind: 'fix', kept: '2026-11-20', corrected_again: 0, sentence: 'Name releases.' }
  fake.status = lessonsStatus([ONCE_LESSON, PROOF_LESSON, fix])
  await start($, on, fake)

  const ui = await lessonsView($)

  const proofStanding = 'kept 20 Nov, corrected 1 time, last 10 Mar'
  expect(await partLines(ui, 'lessons')).toEqual([
    PROOF,
    proofStanding,
    `"${AGAIN}"`,
    '[rewrite] [drop]',
    ONCE,
    'kept 20 Nov, not corrected since',
    '[rewrite] [drop]',
    'Name releases.',
    'kept 20 Nov, not corrected since',
  ])
  expect((await lookOf(ui, proofStanding))?.color).toBe(styleOf('waits').color)
  expect((await buttonsAt(ui, 'part:lessons')).map(button => button.key)).toEqual(['rewrite:proof.md', 'drop:proof.md', 'rewrite:once.md', 'drop:once.md'])
  await ui.unmount()
})

test('rewrite puts the lesson, its file and the words of its corrections in the prompt after what was typed, never sent, and how to keep a new wording', async ($, on) => {
  // Covers: B412
  const fake = new FakeM2b()
  fake.status = lessonsStatus([PROOF_LESSON])
  const world = await start($, on, fake)
  const ui = await lessonsView($)

  await ui.press({ key: 'rewrite:proof.md' })

  expect(world.fills).toEqual([
    `Rewrite my m2b lesson proof.md: "${PROOF}". It is a knowledge lesson for every project. I corrected Claude on it again: "${AGAIN}". ` +
      'Propose a wording that would serve me better, and on my yes keep it with `m2b lesson add`, `replaces` set to that file, keeping what I do not change. ' +
      'Where a file Claude reads, such as a CLAUDE.md, says it wrongly, propose a fix there with `m2b fix add` instead.',
  ])
  // The owner's press first lets a kept lesson replace this one: the core refuses replaces without it.
  expect(fake.lessonRewrites.map(call => [call.args, call.env?.['CLAUDECODE']])).toEqual([[['lesson', 'rewrite', '--', 'proof.md'], '']])
  expect(world.fillModes).toEqual(['append'])
  expect((await partLines(ui, 'lessons'))?.at(-1)).toBe('In your prompt, after what you had typed: Escape takes you there to send it.')
  expect(fake.lessonDrops).toEqual([])
  await ui.unmount()
})

test('drop waits five seconds for undo, then runs m2b lesson drop as the owner, and the lesson says it waits for the next run', async ($, on) => {
  // Covers: B413
  const fake = new FakeM2b()
  fake.status = lessonsStatus([PROOF_LESSON, ONCE_LESSON])
  const { clock } = await start($, on, fake)
  const ui = await lessonsView($)

  await ui.press({ key: 'drop:once.md' })
  expect(await linesAt(ui, 'lesson:once.md')).toEqual([ONCE, 'kept 20 Nov, not corrected since', '[undo] dropping'])
  await ui.press({ key: 'undo:lesson:once.md' })
  await clock.advance(UNDO_MS)
  expect(fake.lessonDrops).toEqual([])

  await ui.press({ key: 'drop:once.md' })
  await clock.advance(UNDO_MS)
  await clock.advance(1)

  expect(fake.lessonDrops.map(call => call.args)).toEqual([['lesson', 'drop', '--', 'once.md']])
  // The owner's own press: the core refuses a drop from a session's shell.
  expect(fake.lessonDrops[0]?.env?.['CLAUDECODE']).toBe('')
  expect(await linesAt(ui, 'lesson:once.md')).toEqual([ONCE, 'kept 20 Nov, not corrected since; dropped, waits for the next run'])
  await ui.unmount()
})

test('a drop the core refuses says why below the lesson, which keeps its buttons', async ($, on) => {
  // Covers: B413
  const fake = new FakeM2b()
  fake.status = lessonsStatus([ONCE_LESSON])
  fake.lessonDropFails = 'the store is not writable on this machine'
  const { clock } = await start($, on, fake)
  const ui = await lessonsView($)

  await ui.press({ key: 'drop:once.md' })
  await clock.advance(UNDO_MS)
  await clock.advance(1)

  const refused = 'm2b could not drop it: the store is not writable on this machine'
  expect((await linesAt(ui, 'lesson:once.md'))?.slice(-2)).toEqual(['[rewrite] [drop]', refused])
  expect((await lookOf(ui, refused))?.color).toBe(styleOf('trouble').color)
  await ui.unmount()
})

test('a lesson that waits for the next run, a drop or a rewrite, says so and has no button', async ($, on) => {
  // Covers: B413
  const fake = new FakeM2b()
  fake.status = lessonsStatus([{ ...PROOF_LESSON, waits: 'rewrite' }, { ...ONCE_LESSON, waits: 'drop' }])
  await start($, on, fake)
  const ui = await lessonsView($)

  expect(await partLines(ui, 'lessons')).toEqual([
    PROOF,
    'kept 20 Nov, corrected 1 time, last 10 Mar; rewritten, waits for the next run',
    `"${AGAIN}"`,
    ONCE,
    'kept 20 Nov, not corrected since; dropped, waits for the next run',
  ])
  expect(await buttonsAt(ui, 'part:lessons')).toEqual([])
  await ui.unmount()
})

test('a rewrite the core does not permit says why below the lesson and puts nothing in the prompt', async ($, on) => {
  // Covers: B412
  const fake = new FakeM2b()
  fake.status = lessonsStatus([PROOF_LESSON])
  fake.lessonRewriteFails = 'the store is not writable on this machine'
  const world = await start($, on, fake)
  const ui = await lessonsView($)

  await ui.press({ key: 'rewrite:proof.md' })

  expect(world.fills).toEqual([])
  expect((await partLines(ui, 'lessons'))?.at(-1)).toBe('m2b could not ask for a rewrite: the store is not writable on this machine')
  await ui.unmount()
})

test('a drop waiting in its undo window is taken back when the pane turns away, and nothing is dropped', async ($, on) => {
  // Covers: B413
  const fake = new FakeM2b()
  fake.status = lessonsStatus([ONCE_LESSON])
  const { clock } = await start($, on, fake)
  const ui = await lessonsView($)

  await ui.press({ key: 'drop:once.md' })
  await ui.press({ key: 'tab:overview:in:aside' })
  await clock.advance(UNDO_MS)
  await clock.advance(1)

  expect(fake.lessonDrops).toEqual([])
  await ui.unmount()
})

test('a lesson whose sentence this session did not read is asked about by its file, and an uncorrected one says no correction', async ($, on) => {
  // Covers: B412
  const fake = new FakeM2b()
  fake.status = lessonsStatus([{ name: 'quiet.md', kind: 'action', kept: '2026-11-21', corrected_again: 0 }])
  const world = await start($, on, fake)
  const ui = await lessonsView($)

  await ui.press({ key: 'rewrite:quiet.md' })

  expect(world.fills[0]?.startsWith('Rewrite my m2b lesson quiet.md. Propose a wording')).toBe(true)
  expect(world.fills[0]).not.toContain('corrected Claude')
  await ui.unmount()
})
