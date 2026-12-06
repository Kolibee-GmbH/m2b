import type { EngineInterface, ResolveInput } from 'claude-code'

import type { BandPress, NoteDay, PaneView } from '../types'
import { DUE_TODAY, OVERDUE, button, part, pressLine, said, styleOf, tickMark, under } from './look'
import type { ButtonSpec, Tone } from './look'
import { runM2b } from './m2b'
import { MONTHS } from './moment'
import { plainLine } from './plain-text'
import { undoKey } from './rows'

/*
 * The tab "Tasks": every open task of the owner's list, as `m2b todos --json` answers at the
 * moment the tab is turned to, in groups by when each is due, a mark before each that ticks it
 * and `change` after it, which opens the field `title` and the days the task can move to. The review task, the candidates and the questions are not among them: the core leaves curator tasks out, and they
 * are answered under "Waits for you".
 *
 * The titles are this module's alone, for the opening that read them, and dropped the moment the
 * pane turns away, as a topic's lines are: the session's state is one every plugin can read, and a
 * task list holds far more than the tasks due today the band shows.
 */

/** One open task as the tab draws it; `due` as the core writes it, a day or a day with a time. */
export type OpenTask = { id: string; title: string; due: string | null }

export type TaskGroup = 'overdue' | 'today' | 'soon' | 'later' | 'undated'

export type TasksLook =
  | { state: 'reading' }
  | { state: 'read'; today: string; groups: Record<TaskGroup, OpenTask[]>; unreadable: string[] }
  | { state: 'failed'; error: string }

const GROUPS: readonly { group: TaskGroup; title: string }[] = [
  { group: 'overdue', title: 'Overdue' },
  { group: 'today', title: 'Today' },
  { group: 'soon', title: 'Next 7 days' },
  { group: 'later', title: 'Later' },
  { group: 'undated', title: 'Without a date' },
]

/** What a press on a row writes: the mark completes the task, the field renames it, a day moves it. */
export type TaskVerb = 'complete' | 'rename' | 'move'

/** The task whose row `change` opened, with the title as it stands in its field. */
type Changing = { id: string; draft: string }

/** What a press on a row that waits or writes does, in words, and the title the row shows below it. */
type Doing = { words: string; title: string }

// The look the pane shows, with the press that asked for it; what a command refused on a row,
// until the next press there; the row `change` opened, and what a press on a row does. All the
// module's own, gone when the pane turns away: the titles never stand in the session's state.
let held: { press: string; look: TasksLook } | null = null
const refusals = new Map<string, { verb: TaskVerb; reason: string }>()
let changing: Changing | null = null
const doing = new Map<string, Doing>()

export function beginTasks(press: string): void {
  held = { press, look: { state: 'reading' } }
  refusals.clear()
  changing = null
  doing.clear()
}

/** Puts m2b's answer in place for the press that asked; false, and nothing kept, once the pane turned away. */
export function fillTasks(press: string, look: TasksLook): boolean {
  if (held === null || held.press !== press) {
    return false
  }
  held = { press, look }
  return true
}

export function heldTasks(press: string): TasksLook {
  return held !== null && held.press === press ? held.look : { state: 'reading' }
}

/** Whether anything is kept at all. Nothing outside the module can read what it keeps, so its tests ask this. */
export function holdsTasks(): boolean {
  return held !== null || refusals.size > 0 || changing !== null || doing.size > 0
}

export function forgetTasksUnless(view: PaneView | null): void {
  if (held !== null && !(view !== null && view.kind === 'tasks' && view.press === held.press)) {
    held = null
    refusals.clear()
    changing = null
    doing.clear()
  }
}

/** `change` on a row: its field opens with the task's title; any other row's field closes. */
export function openChange(opening: string, task: OpenTask): void {
  if (held !== null && held.press === opening) {
    changing = { id: task.id, draft: task.title }
  }
}

/** `close`, and a change written: the field of the task `id` closes. */
export function closeChange(id: string): void {
  if (changing?.id === id) {
    changing = null
  }
}

/** Every change of the text in the open field, kept so it is drawn again and given back after undo. */
export function typedTitle(id: string, value: string): void {
  if (changing?.id === id) {
    changing.draft = value
  }
}

/**
 * Enter in the field of the task `id`: the title to write, or null for a text of blanks alone,
 * which writes nothing. The text stays in the field, so undo and a refusal find it there.
 */
export function takeTitle(id: string, value: string): string | null {
  if (changing?.id !== id) {
    return null
  }
  changing.draft = value
  return plainLine(value).trim() === '' ? null : value
}

/** What a press on the row of the task `id` does while it waits and writes; null once it is over. */
export function noteDoing(id: string, what: Doing | null): void {
  if (what === null) {
    doing.delete(id)
  } else {
    doing.set(id, what)
  }
}

/**
 * Notes what `m2b tasks complete` refused on a row, or clears it with null, for the opening
 * `opening` names alone: a refusal that comes once the pane turned away, or opened the tab anew,
 * is dropped with that opening.
 */
export function noteRefusal(opening: string, id: string, reason: string | null, verb: TaskVerb = 'complete'): void {
  if (held === null || held.press !== opening) {
    return
  }
  if (reason === null) {
    refusals.delete(id)
  } else {
    refusals.set(id, { verb, reason })
  }
}

// The presses stand in the session's state, which every plugin reads. With the markdown backend a
// task's id can be the name of its file, which often is its title; so a press is held under a
// number the module gives each id, and the id stays here. The numbers carry this load of the
// module: a press an earlier load is still writing keeps its row locked under its own key, which
// no row of this load bears.
const pressKeys = new Map<string, string>()
const LOAD = `${Date.now().toString(36)}${Math.random().toString(36).slice(2, 6)}`

/** The key under which the presses hold a press on the mark of the task `id`. */
export function taskPressKey(id: string): string {
  let key = pressKeys.get(id)
  if (key === undefined) {
    key = `task:${LOAD}:${pressKeys.size + 1}`
    pressKeys.set(id, key)
  }
  return key
}

const READ_TIMEOUT_MS = 20_000
/** What a press on the mark says where the task is no longer open when its undo window is over. */
export const NO_LONGER_OPEN = 'it is no longer open in the task list; nothing was written'
// The exit of the core's command line for a command that ran and found something to act on.
const EXIT_PROBLEM = 1
const OTHER_SHAPE = 'm2b answered something other than the task list'
const READING = 'm2b is reading the task list…'
const NOTHING_OPEN = 'No open tasks.'
// The one part where no group can be named; a part never bears the name of its tab.
const OPEN_TASKS = 'Open'
const NOT_LISTED = 'Not listed'

/** Reads the open tasks as the list holds them now; whatever fails, the look says why. */
export async function readTasks($: EngineInterface): Promise<TasksLook> {
  const outcome = await runM2b($, ['todos', '--json'], READ_TIMEOUT_MS)
  if (!outcome.ok) {
    // A task file that holds no task ends the command with exit 1, after the tasks it could read.
    const answer = outcome.exitCode === EXIT_PROBLEM && outcome.stdout ? parseTasks(outcome.stdout) : null
    return answer !== null && answer.state === 'read' && answer.unreadable.length > 0 ? answer : { state: 'failed', error: outcome.error }
  }
  return outcome.isCut ? { state: 'failed', error: 'the task list was too long to read' } : parseTasks(outcome.stdout)
}

function isOpenTask(value: unknown): value is { id: string; title: string; due: string | null } {
  if (typeof value !== 'object' || value === null) {
    return false
  }
  const task = value as Record<string, unknown>
  return typeof task['id'] === 'string' && typeof task['title'] === 'string' && (task['due'] === null || typeof task['due'] === 'string')
}

function tasksOf(value: unknown): OpenTask[] | null {
  return Array.isArray(value) && value.every(isOpenTask) ? value.map(({ id, title, due }) => ({ id, title, due })) : null
}

/**
 * The answer of `m2b todos --json`, its group of the next seven days split into today and after:
 * the core counts today among them. One of any other shape is could not read, never no tasks.
 */
export function parseTasks(text: string): TasksLook {
  let answer: unknown
  try {
    answer = JSON.parse(text)
  } catch {
    return { state: 'failed', error: OTHER_SHAPE }
  }
  if (typeof answer !== 'object' || answer === null) {
    return { state: 'failed', error: OTHER_SHAPE }
  }
  const fields = answer as Record<string, unknown>
  const overdue = tasksOf(fields['overdue'])
  const soon = tasksOf(fields['due_within_7_days'])
  const later = tasksOf(fields['later'])
  const undated = tasksOf(fields['without_date'])
  const today = fields['today']
  if (overdue === null || soon === null || later === null || undated === null || typeof today !== 'string') {
    return { state: 'failed', error: OTHER_SHAPE }
  }
  const isToday = (task: OpenTask) => task.due !== null && dayOf(task.due) === today
  return {
    state: 'read',
    today,
    unreadable: unreadableOf(fields['unreadable']),
    groups: { overdue, today: soon.filter(isToday), soon: soon.filter(task => !isToday(task)), later, undated },
  }
}

/** The reasons the core gives for the task files it could not read; each names its file. */
function unreadableOf(value: unknown): string[] {
  if (!Array.isArray(value)) {
    return []
  }
  return value.flatMap(item => (typeof item === 'object' && item !== null && typeof item['reason'] === 'string' ? [item['reason']] : []))
}

/** Whether a list read holds the task `id` as open. */
export function isOpenIn(look: Extract<TasksLook, { state: 'read' }>, id: string): boolean {
  return Object.values(look.groups).some(tasks => tasks.some(task => task.id === id))
}

function dayOf(due: string): string {
  return due.slice(0, 10)
}

const WEEKDAYS = ['Sun', 'Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat'] as const
const DAY = /^(\d{4})-(\d{2})-(\d{2})/
const TIME = /T(\d{2}:\d{2})/

/**
 * When a task is due, in the words of the part "Today" where it is overdue or due today, else its
 * day (`Thu 20 Nov`, the year where it is not this one); a time of day follows the day.
 */
export function whenDue(task: OpenTask, group: TaskGroup, today: string): string {
  if (task.due === null) {
    return ''
  }
  const time = TIME.exec(task.due)?.[1]
  const at = time === undefined ? '' : ` ${time}`
  if (group === 'overdue') {
    return OVERDUE
  }
  if (group === 'today') {
    return `${DUE_TODAY}${at}`
  }
  const parts = DAY.exec(task.due)
  if (parts === null) {
    return plainLine(task.due)
  }
  const [, year, month, day] = parts
  const weekday = WEEKDAYS[new Date(`${year}-${month}-${day}T12:00:00Z`).getUTCDay()]
  const monthName = MONTHS[Number(month) - 1] ?? month
  const sameYear = year === today.slice(0, 4)
  return `${weekday} ${Number(day)} ${monthName}${sameYear ? '' : ` ${year}`}${at}`
}

const TONES: Readonly<Record<TaskGroup, Tone>> = {
  overdue: 'overdue',
  today: 'dueToday',
  soon: 'quiet',
  later: 'quiet',
  undated: 'quiet',
}

/**
 * What a row's buttons do: the mark completes the task after the undo window, `undo` takes the
 * press back; `change` opens the field and the days, `close` closes them, Enter in the field
 * renames the task and a day moves it, each after the undo window too.
 */
export type TaskActions = {
  done: (task: OpenTask) => Promise<void>
  undo: (id: string) => Promise<void>
  change: (task: OpenTask) => Promise<void>
  close: (id: string) => Promise<void>
  rename: (task: OpenTask, value: string) => Promise<void>
  redate: (task: OpenTask, day: NoteDay) => Promise<void>
}

/** The days a task can move to, as the note field offers them for its task. */
export const TASK_DAYS: readonly { day: NoteDay; label: string }[] = [
  { day: 'today', label: 'today' },
  { day: 'tomorrow', label: 'tomorrow' },
  { day: 'week', label: 'in a week' },
  { day: 'none', label: 'no day' },
]

/** What a press on a row does, in a word, by its action. */
const PRESS_WORDS: Partial<Record<BandPress['action'], string>> = { complete: 'completing', rename: 'renaming', redate: 'moving' }

/** The key of the field `title` of the open row: one row's field is open at a time. */
export const TITLE_FIELD = 'task:title'
// Below this width of the pane's body the label would leave the title a few characters.
const LABEL_FROM_COLUMNS = 36

/**
 * One task on its lines: the mark that ticks it, when it is due in its group's color, its title
 * and `change`; once `change` is pressed, `close` in its place and below the field `title` and the
 * days. While a press waits, `undo` and what it will do, the title below; while it writes, that
 * line alone; what the command refused stands below the row until the next press there.
 */
function taskRow(
  $: EngineInterface,
  e: ResolveInput,
  task: OpenTask,
  group: TaskGroup,
  today: string,
  pressed: BandPress | undefined,
  actions: TaskActions,
  columns: number,
) {
  const ui = $.ui.resolve(e)
  const { Box, Input, Text } = ui
  const title = plainLine(task.title)
  // The words of the press itself where the module no longer holds them: the write is over, the band still reloads.
  const what = doing.get(task.id) ?? { words: PRESS_WORDS[pressed?.action ?? 'complete'] ?? 'completing', title: task.title }
  if (pressed?.phase === 'writing') {
    return <Box key={`task:${task.id}`}>{said(ui, `${what.words}: ${plainLine(what.title)}`, 'quiet')}</Box>
  }
  if (pressed?.phase === 'waiting') {
    // The title below: beside `[ undo ] completing` a narrow pane would leave it a column or two.
    return (
      <Box key={`task:${task.id}`} flexDirection="column">
        {pressLine(ui, [{ key: undoKey(task.id), label: 'undo', kind: 'default', onPress: () => actions.undo(task.id) }], what.words)}
        <Text wrap="wrap">{plainLine(what.title)}</Text>
      </Box>
    )
  }
  const isChanging = changing?.id === task.id
  const when = whenDue(task, group, today)
  const toggle: ButtonSpec = isChanging
    ? { key: `close:${task.id}`, label: 'close', kind: 'quiet', onPress: () => void actions.close(task.id) }
    : { key: `change:${task.id}`, label: 'change', kind: 'quiet', onPress: () => void actions.change(task) }
  // The mark, the day and the button are kept whole, so a narrow pane wraps the title and never breaks them.
  const line = (
    <Box flexDirection="row" columnGap={1}>
      <Box flexShrink={0}>{tickMark(ui, { key: `done:${task.id}`, onPress: () => actions.done(task) })}</Box>
      {when !== '' && (
        <Box flexShrink={0}>
          <Text {...styleOf(TONES[group])}>{when}</Text>
        </Box>
      )}
      <Text wrap="wrap">{title}</Text>
      <Box flexShrink={0}>{button(ui, toggle)}</Box>
    </Box>
  )
  const refusal = refusals.get(task.id)
  return (
    <Box key={`task:${task.id}`} flexDirection="column">
      {line}
      {isChanging && changing !== null && (
        <Input
          key={TITLE_FIELD}
          {...(columns >= LABEL_FROM_COLUMNS ? { label: 'title', placeholder: 'the task as it should read' } : { placeholder: 'title' })}
          // Drawn as a plain line: a control character in a drawn text makes the engine refuse the pane.
          value={plainLine(changing.draft)}
          submitLabel="rename"
          onInput={value => typedTitle(task.id, value)}
          onSubmit={value => void actions.rename(task, value)}
        />
      )}
      {isChanging && (
        <Box key={`task:${task.id}:days`} flexDirection="row" columnGap={1} flexWrap="wrap">
          <Text {...styleOf('quiet')}>day:</Text>
          {TASK_DAYS.map(one =>
            button(ui, { key: `task:day:${one.day}`, label: one.label, kind: 'default', onPress: () => void actions.redate(task, one.day) }),
          )}
        </Box>
      )}
      {refusal !== undefined && under(ui, `m2b could not ${refusal.verb} it: ${plainLine(refusal.reason)}`, 'trouble')}
    </Box>
  )
}

/** The tab's view: one part for each group that holds a task, in the order a day passes. */
export function tasksPane(
  $: EngineInterface,
  e: ResolveInput,
  look: TasksLook,
  presses: Record<string, BandPress>,
  actions: TaskActions,
  columns: number,
) {
  const ui = $.ui.resolve(e)
  if (look.state !== 'read') {
    const line =
      look.state === 'reading' ? said(ui, READING, 'quiet') : said(ui, `m2b could not read the task list: ${plainLine(look.error)}`, 'trouble')
    return part(ui, { key: 'tasks', title: OPEN_TASKS, waits: false, columns }, [line])
  }
  const shown = GROUPS.filter(({ group }) => look.groups[group].length > 0)
  const notListed = look.unreadable.map(reason => said(ui, `m2b could not read ${plainLine(reason)}; this task is not listed until the file is fixed.`, 'trouble'))
  if (shown.length === 0) {
    return part(ui, { key: 'tasks', title: OPEN_TASKS, waits: false, columns }, [
      ...notListed,
      ...(notListed.length === 0 ? [said(ui, NOTHING_OPEN, 'quiet')] : []),
    ])
  }
  const parts = shown.map(({ group, title }) =>
    part(
      ui,
      { key: `tasks:${group}`, title, waits: false, columns },
      look.groups[group].map(task => taskRow($, e, task, group, look.today, presses[taskPressKey(task.id)], actions, columns)),
    ),
  )
  return notListed.length === 0 ? parts : [part(ui, { key: 'tasks:unreadable', title: NOT_LISTED, waits: false, columns }, notListed), ...parts]
}
