import { expect, test } from 'claude-code/testing'
import type { Engine } from 'claude-code/testing'

import { FakeM2b, linesAt, pane, pressTab, start, viewButtons } from './harness'

const PANE = 'm2b'
const UNDO_MS = 5_000
const LADDER = 'Return the ladder to Sam'
const PHOTOS = 'Sort the photos from Porto'
const FIELD = 'task:title'
const DAYS = ['task:day:today', 'task:day:tomorrow', 'task:day:week', 'task:day:none']

async function tasksView($: Engine, columns = 80) {
  await $.command.run({
    command: 'm2b-pane',
    args: '',
    origin: { kind: 'composer' },
    presentation: { isFullscreen: false, columns: 100 },
  })
  const ui = await $.ui.mount({ ...pane(PANE, columns), surface: 'terminal' })
  await pressTab(ui, 'tasks')
  return ui
}

type Pane = Awaited<ReturnType<typeof tasksView>>

function oneTask(id = 't1'): FakeM2b {
  return new FakeM2b().todo('later', id, LADDER, '2026-04-02')
}

/** Types `text` into the open field and presses Enter. */
async function rename(ui: Pane, text: string): Promise<void> {
  await ui.input({ key: FIELD, text, kind: 'change' })
  await ui.input({ key: FIELD, text })
}

test('each row has change after its title; pressed, the field title holds the title, the days stand below it, and close beside the row', async ($, on) => {
  // Covers: B327
  await start($, on, oneTask().todo('without_date', 't2', PHOTOS))
  const ui = await tasksView($)

  expect(await linesAt(ui, 'task:t1')).toEqual([`○ Thu 2 Apr ${LADDER} [change]`])
  expect(await viewButtons(ui)).toEqual(['done:t1', 'change:t1', 'done:t2', 'change:t2'])

  await ui.press({ key: 'change:t1' })

  expect((await ui.find({ key: FIELD }))?.props).toMatchObject({ value: LADDER, submitLabel: 'rename' })
  expect(await viewButtons(ui)).toEqual(['done:t1', 'close:t1', ...DAYS, 'done:t2', 'change:t2'])
  expect(await linesAt(ui, 'task:t1:days')).toEqual(['day: [today] [tomorrow] [in a week] [no day]'])

  await ui.press({ key: 'close:t1' })

  expect(await ui.find({ key: FIELD })).toBeUndefined()
  expect(await viewButtons(ui)).toEqual(['done:t1', 'change:t1', 'done:t2', 'change:t2'])
  await ui.unmount()
})

test('a new title is written after five seconds of undo, after --, and the tab reads the list again', async ($, on) => {
  // Covers: B327
  const fake = oneTask('-r-ladder.md')
  const { clock } = await start($, on, fake)
  const ui = await tasksView($)
  await ui.press({ key: 'change:-r-ladder.md' })

  await rename(ui, 'Return the ladder and the saw to Sam')

  expect(await linesAt(ui, 'task:-r-ladder.md')).toEqual(['[undo] renaming', 'Return the ladder and the saw to Sam'])
  await clock.advance(UNDO_MS - 1)
  expect(fake.writes()).toEqual([])
  await clock.advance(2)

  expect(fake.writes()).toEqual([['tasks', 'rename', '--', '-r-ladder.md', 'Return the ladder and the saw to Sam']])
  expect(await linesAt(ui, 'task:-r-ladder.md')).toEqual(['○ Thu 2 Apr Return the ladder and the saw to Sam [change]'])
  expect(await ui.find({ key: FIELD })).toBeUndefined()
  await ui.unmount()
})

test('undo gives the typed title back into the field and writes nothing', async ($, on) => {
  // Covers: B327
  const fake = oneTask()
  const { clock } = await start($, on, fake)
  const ui = await tasksView($)
  await ui.press({ key: 'change:t1' })
  await rename(ui, 'Return the saw to Sam')

  await ui.press({ key: 'undo:t1' })
  await clock.advance(10_000)

  expect(fake.writes()).toEqual([])
  expect((await ui.find({ key: FIELD }))?.props['value']).toBe('Return the saw to Sam')
  await ui.unmount()
})

test('a title of blanks writes nothing, and the field stays open', async ($, on) => {
  // Covers: B327
  const fake = oneTask()
  const { clock } = await start($, on, fake)
  const ui = await tasksView($)
  await ui.press({ key: 'change:t1' })

  await rename(ui, '   ')
  await clock.advance(10_000)

  expect(fake.writes()).toEqual([])
  expect(await ui.find({ key: FIELD })).toBeDefined()
  await ui.unmount()
})

test('a day pressed moves the task to that day after five seconds of undo; the id it has then is the one the row bears', async ($, on) => {
  // Covers: B327
  const fake = oneTask()
  fake.redatedId = 'NEW-ID'
  const { clock } = await start($, on, fake)
  const ui = await tasksView($)
  await ui.press({ key: 'change:t1' })

  await ui.press({ key: 'task:day:tomorrow' })

  expect(await linesAt(ui, 'task:t1')).toEqual(['[undo] moving to tomorrow', LADDER])
  await clock.advance(UNDO_MS + 1)

  expect(fake.writes()).toEqual([['tasks', 'due', '--', 't1', '2026-03-15']])
  expect(await linesAt(ui, 'task:NEW-ID')).toEqual([`○ Sun 15 Mar ${LADDER} [change]`])
  expect(await viewButtons(ui)).toEqual(['done:NEW-ID', 'change:NEW-ID'])
  await ui.unmount()
})

test('no day takes the day away', async ($, on) => {
  // Covers: B327
  const fake = oneTask()
  const { clock } = await start($, on, fake)
  const ui = await tasksView($)
  await ui.press({ key: 'change:t1' })

  await ui.press({ key: 'task:day:none' })
  await clock.advance(UNDO_MS + 1)

  expect(fake.writes()).toEqual([['tasks', 'due', '--', 't1', 'none']])
  expect(await linesAt(ui, 'part:tasks:undated')).toEqual(['Without a date', `○ ${LADDER} [change]`])
  await ui.unmount()
})

test('refused, the row stays open and says why under it in the error color, the title typed back in the field', async ($, on) => {
  // Covers: B327
  const fake = oneTask()
  fake.changeFails = 'the task t1 is m2b\'s own (review); it is answered, not renamed or redated'
  const { clock } = await start($, on, fake)
  const ui = await tasksView($)
  await ui.press({ key: 'change:t1' })

  await rename(ui, 'Something else')
  await clock.advance(UNDO_MS + 1)

  const lines = await linesAt(ui, 'task:t1')
  expect(lines?.at(-1)).toBe("m2b could not rename it: the task t1 is m2b's own (review); it is answered, not renamed or redated")
  expect((await ui.find({ key: FIELD }))?.props['value']).toBe('Something else')
  await ui.unmount()
})

test('a task no longer open when the five seconds are over is not changed, and its row says so', async ($, on) => {
  // Covers: B327
  const fake = oneTask()
  const { clock } = await start($, on, fake)
  const ui = await tasksView($)
  await ui.press({ key: 'change:t1' })
  await ui.press({ key: 'task:day:week' })

  fake.completeTodo('t1')
  await clock.advance(UNDO_MS + 1)

  expect(fake.writes()).toEqual([])
  await ui.unmount()
})

test("the session's state holds no title, neither the task's nor one typed into the field", async ($, on) => {
  // Covers: B327
  const fake = oneTask()
  const writes: string[] = []
  on('state.set', (_, e, next) => {
    writes.push(JSON.stringify(e))
    return next(e)
  })
  const { clock } = await start($, on, fake)
  const ui = await tasksView($)
  await ui.press({ key: 'change:t1' })

  await rename(ui, 'Return the secret saw to Sam')
  await clock.advance(UNDO_MS + 1)

  const kept = writes.join('\n')
  expect(kept).toContain('"kind":"tasks"')
  expect(kept).not.toContain('secret saw')
  expect(kept).not.toContain(LADDER)
  await ui.unmount()
})

test('a press that waits keeps its words when the tab is left and opened again: the titles are dropped, the action is not', async ($, on) => {
  // Covers: B327
  const fake = oneTask()
  const { clock } = await start($, on, fake)
  const ui = await tasksView($)
  await ui.press({ key: 'change:t1' })
  await rename(ui, 'Return the saw to Sam')

  await pressTab(ui, 'overview')
  await pressTab(ui, 'tasks')

  expect(await linesAt(ui, 'task:t1')).toEqual(['[undo] renaming', LADDER])
  await clock.advance(UNDO_MS + 1)
  expect(fake.writes()).toEqual([['tasks', 'rename', '--', 't1', 'Return the saw to Sam']])
  await ui.unmount()
})
