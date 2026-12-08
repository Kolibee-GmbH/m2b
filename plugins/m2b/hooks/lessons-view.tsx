import type { ElementTable, EngineInterface, RenderChildren, ResolveInput } from 'claude-code'

import type { BandPress, LessonStanding, PaneView } from '../types'
import { part, pressLine, said, styleOf, under } from './look'
import type { ButtonSpec } from './look'
import { plainLine, withoutHidden } from './plain-text'
import { notFilled } from './radar-tab'
import type { PromptFillOutcome } from './radar-tab'
import { undoKey } from './rows'
import { isMarked, lessonCorrections, lessonStanding, lessonTitle } from './status-line'
import type { LessonWords } from './status-line'

/*
 * The view of the lessons, beside the seven tabs, which `show` on the Overview's line of the lessons
 * opens: each lesson the owner kept, those marked as not working first (corrected lately or often),
 * with its sentence, how it does since it was kept and what the owner typed each time. A lesson in
 * `memory/lessons/` has `rewrite`, which puts a request in the prompt box to rewrite it with the
 * owner, and `drop`, which after the undo window asks the next run to remove it (`m2b lesson drop`,
 * as the owner's own press). Nothing here writes a lesson: the run's harvest does, in code. A lesson
 * kept as a fix of a file has neither: its words stand in that file.
 */

/** What the view draws from: the lessons as the band last read them, the words of their corrections, and now. */
export type LessonsModel = { lessons: readonly LessonStanding[]; words: ReadonlyMap<string, LessonWords>; nowMs: number }

export type LessonActions = {
  rewrite: (lesson: LessonStanding) => Promise<void>
  drop: (name: string) => Promise<void>
  undo: (name: string) => Promise<void>
}

// The kind `m2b status` gives a lesson kept as a fix of its source.
const FIX_KIND = 'fix'
const TITLE = 'Lessons'
const NONE = 'No lesson kept yet. Say "keep this as a lesson: …" in a session.'

// What came of the last press on `rewrite`, and what `m2b lesson drop` refused, each below its lesson.
let asked: { name: string; outcome: PromptFillOutcome } | null = null
const refusals = new Map<string, string>()

/** Notes what became of a press on `rewrite`, said below that lesson until the next such press. */
export function noteRewriteAsked(name: string, outcome: PromptFillOutcome): void {
  asked = { name, outcome }
}

/** Notes what `m2b lesson drop` refused on a lesson, or clears it. */
export function noteDropRefusal(name: string, reason: string | null): void {
  if (reason === null) {
    refusals.delete(name)
  } else {
    refusals.set(name, reason)
  }
}

/** Drops what the view keeps the moment the pane turns away from it. */
export function forgetLessonsUnless(view: PaneView | null): void {
  if (view?.kind !== 'lessons') {
    asked = null
    refusals.clear()
  }
}

/** Whether the view keeps anything; its tests ask this. */
export function holdsLessons(): boolean {
  return asked !== null || refusals.size > 0
}

const PRESS_PREFIX = 'lesson:'

/** The key under which the presses hold a press on `drop` of the lesson `name`. */
export function lessonPressKey(name: string): string {
  return `${PRESS_PREFIX}${name}`
}

/** Whether a press is a drop of this view: away from the view, nobody could take it back. */
export function isLessonPressKey(key: string): boolean {
  return key.startsWith(PRESS_PREFIX)
}

// As much of each correction as the request quotes; and how many of them, the latest last.
const QUOTED_MAX = 300
const QUOTED_COUNT = 5

function quoted(text: string): string {
  const line = withoutHidden(plainLine(text)).trim()
  return line.length > QUOTED_MAX ? `${line.slice(0, QUOTED_MAX - 1)}…` : line
}

/**
 * What `rewrite` puts in the prompt box: the lesson's file and sentence, the owner's own words each
 * time they corrected Claude on it again, and how to keep a better wording on their yes: a lesson
 * kept with `replaces`, which the next run files in its place, or a fix where a file Claude reads
 * says it wrongly.
 */
export function rewriteText(lesson: LessonStanding, words: ReadonlyMap<string, LessonWords>): string {
  const own = words.get(lesson.name)
  const said = (own?.correctedBy ?? []).slice(-QUOTED_COUNT).map(one => `"${quoted(one)}"`)
  return [
    own === undefined ? `Rewrite my m2b lesson ${quoted(lesson.name)}.` : `Rewrite my m2b lesson ${quoted(lesson.name)}: "${quoted(own.sentence)}".`,
    ...(own?.kept === undefined ? [] : [`It is ${keptAs(lesson.kind, own.kept)}.`]),
    ...(said.length === 0 ? [] : [`I corrected Claude on it again: ${said.join('; ')}.`]),
    'Propose a wording that would serve me better, and on my yes keep it with `m2b lesson add`, `replaces` set to that file, keeping what I do not change.',
    'Where a file Claude reads, such as a CLAUDE.md, says it wrongly, propose a fix there with `m2b fix add` instead.',
  ].join(' ')
}

/** How a lesson is kept, for a rewrite that keeps it so: `an action lesson for every project, words: scripts/check, unless: --quick`. */
function keptAs(kind: string, kept: NonNullable<LessonWords['kept']>): string {
  const parts = [`${kind === 'action' ? 'an action' : 'a knowledge'} lesson for ${quoted(kept.for)}`]
  if (kept.words.length > 0) {
    parts.push(`words: ${kept.words.map(quoted).join(', ')}`)
  }
  if (kept.unless.length > 0) {
    parts.push(`unless: ${kept.unless.map(quoted).join(', ')}`)
  }
  return parts.join(', ')
}

/** The lessons, those marked first, each as the order `m2b status` gives them otherwise. */
function ordered(model: LessonsModel): LessonStanding[] {
  const marked = model.lessons.filter(lesson => isMarked(lesson))
  return [...marked, ...model.lessons.filter(lesson => !isMarked(lesson))]
}

export function lessonsPane(
  $: EngineInterface,
  e: ResolveInput,
  model: LessonsModel,
  presses: Record<string, BandPress>,
  actions: LessonActions,
  columns: number,
) {
  const ui = $.ui.resolve(e)
  const body = model.lessons.length === 0 ? [said(ui, NONE, 'quiet')] : ordered(model).map(lesson => lessonRow(ui, lesson, model, presses[lessonPressKey(lesson.name)], actions))
  return [part(ui, { key: 'lessons', title: TITLE, waits: false, columns }, body)]
}

/**
 * One lesson: its sentence, how it does in the color that waits where it is marked, the words of each
 * correction; then what can be done, or what waits for the next run.
 */
function lessonRow(
  ui: Pick<ElementTable, 'Box' | 'Button' | 'Text'>,
  lesson: LessonStanding,
  model: LessonsModel,
  pressed: BandPress | undefined,
  actions: LessonActions,
) {
  const { Box, Text } = ui
  const key = `lesson:${lesson.name}`
  const refusal = refusals.get(lesson.name)
  const outcome = asked?.name === lesson.name ? asked.outcome : null
  return (
    <Box key={key} flexDirection="column">
      <Text {...styleOf('strong')} wrap="wrap">
        {lessonTitle(lesson, model.words)}
      </Text>
      {under(ui, lessonStanding(lesson, model.nowMs), isMarked(lesson) ? 'waits' : 'quiet', `standing:${lesson.name}`)}
      {lessonCorrections(lesson, model.words).map((words, at) => under(ui, words, 'quiet', `said:${lesson.name}:${at}`))}
      {pressRow(ui, lesson, pressed, actions)}
      {outcome !== null && under(ui, outcome.line, outcome.isFilled ? 'quiet' : 'trouble', `asked:${lesson.name}`)}
      {refusal !== undefined && under(ui, `m2b could not drop it: ${plainLine(refusal)}`, 'trouble', `refused:${lesson.name}`)}
    </Box>
  )
}

function pressRow(ui: Pick<ElementTable, 'Box' | 'Button' | 'Text'>, lesson: LessonStanding, pressed: BandPress | undefined, actions: LessonActions): RenderChildren {
  if (lesson.kind === FIX_KIND || lesson.waits !== undefined) {
    return null
  }
  if (pressed?.phase === 'writing') {
    return under(ui, 'dropping…', 'quiet', `dropping:${lesson.name}`)
  }
  if (pressed?.phase === 'waiting') {
    return pressLine(ui, [{ key: undoKey(lessonPressKey(lesson.name)), label: 'undo', kind: 'default', onPress: () => void actions.undo(lesson.name) }], 'dropping')
  }
  const buttons: ButtonSpec[] = [
    { key: `rewrite:${lesson.name}`, label: 'rewrite', kind: 'quiet', onPress: () => void actions.rewrite(lesson) },
    { key: `drop:${lesson.name}`, label: 'drop', kind: 'quiet', onPress: () => void actions.drop(lesson.name) },
  ]
  return pressLine(ui, buttons)
}

/**
 * What the line below `rewrite` says once the request is in the prompt box, or why it is not, as
 * `ask` on a radar entry says it.
 */
export function rewriteAsked(isFilled: boolean, refusal: string | undefined): PromptFillOutcome {
  if (isFilled) {
    return { line: 'In your prompt, after what you had typed: Escape takes you there to send it.', isFilled }
  }
  if (refusal === 'unanswered') {
    return { line: 'No app answered: the request may be in your prompt.', isFilled }
  }
  return { line: `m2b could not put it in your prompt: ${notFilled(refusal)}.`, isFilled }
}
