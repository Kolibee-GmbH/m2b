import { expect, test } from 'claude-code/testing'

import type { Engine } from 'claude-code/testing'

import { radarVerdictFor } from '../../hooks/tools'
import { FakeM2b, HANDING_IN_ON, RADAR_ADD_ON, SESSION_ID, fail, ok, start } from './harness'

const RADAR = 'mcp__m2b__radar'

const SLIDES = {
  action: 'add',
  kind: 'promise',
  who: 'Kim Lee',
  text: 'The slides',
  quote: "I'll have the slides to you by Monday",
}
const CONFIRMED = { action: 'add', kind: 'promise', who: 'Kim Lee', text: 'The slides', confirmed: true }

/** A machine on which the owner turned `radar.add` on, and handing in too where asked. */
function radarOn(handingIn = false): FakeM2b {
  const fake = new FakeM2b()
  fake.machineConfigText = handingIn
    ? JSON.stringify({ version: 1, sessions: { propose: true }, radar: { add: true } })
    : RADAR_ADD_ON
  return fake
}

function called($: Engine, args: Record<string, unknown>) {
  return $.tool.call({ tool: RADAR, ...args } as Parameters<Engine['tool']['call']>[0])
}

/** The error the model reads: a deny at `tool.run` comes back as the call's error, as a tool's own. */
function errorOf(answer: unknown): string {
  expect(answer).toHaveProperty('isError', true)
  return String((answer as { text: unknown }).text)
}

function resultOf(answer: unknown): string {
  expect(answer).toHaveProperty('result')
  return String((answer as { result: unknown }).result)
}

test('the radar tool is offered only where radar.add is on, in the prompt from the start', async ($, on) => {
  // Covers: B340
  const off = await start($, on, new FakeM2b())
  expect(off.tools.map(tool => tool.name)).toEqual(['note', 'search'])
})

test('a sweep run m2b started is offered the radar tool whatever radar.add says', async ($, on) => {
  // Covers: B358
  const run = await start($, on, new FakeM2b(), { M2B_RADAR_SWEEP_RUN: '1' })
  expect(run.tools.map(tool => tool.name)).toEqual(['note', 'search', 'radar'])
})

test('with radar.add on the mod offers the radar tool with its actions and kinds', async ($, on) => {
  // Covers: B340
  const { tools } = await start($, on, radarOn())
  expect(tools.map(tool => tool.name)).toEqual(['note', 'search', 'radar'])
  const radar = tools.at(-1)
  expect(radar?.isDeferred).toBe(false)
  const schema = radar?.inputSchema as { properties: { action: { enum: string[] }; kind: { enum: string[] } } }
  expect(schema.properties.action.enum).toEqual(['add', 'close'])
  expect(schema.properties.kind.enum).toEqual(['promise', 'ask', 'wait'])
  expect(Object.keys(schema.properties)).toEqual(expect.arrayContaining(['source', 'at']))
  expect(radar?.description).toContain('Words that stand only in your own answer')
  expect(radar?.description).toContain('Never set `confirmed` without their yes in this session.')
})

test('beside the radar tool propose offers no commitment and no day', async ($, on) => {
  // Covers: B340
  const { tools } = await start($, on, radarOn(true))
  expect(tools.map(tool => tool.name)).toEqual(['note', 'search', 'propose', 'radar'])
  const propose = tools.find(tool => tool.name === 'propose')
  const schema = propose?.inputSchema as { properties: Record<string, { enum?: string[] }> }
  expect(schema.properties['kind']?.enum).toEqual(['person', 'agreement', 'personal'])
  expect(Object.keys(schema.properties)).not.toContain('due')
  expect(propose?.description).not.toContain('`commitment`')
  expect(propose?.description).toContain('go to the radar tool, never here')
})

test('without the radar tool propose keeps its four kinds', async ($, on) => {
  // Covers: B340
  const fake = new FakeM2b()
  fake.machineConfigText = HANDING_IN_ON
  const { tools } = await start($, on, fake)
  const schema = tools.find(tool => tool.name === 'propose')?.inputSchema as { properties: { kind: { enum: string[] } } }
  expect(schema.properties.kind.enum).toContain('commitment')
})

test("a call hands the tool's fields and the session's id to m2b radar from-session, as no session's shell", async ($, on) => {
  // Covers: B340
  const fake = radarOn()
  await start($, on, fake)
  const swept = { ...SLIDES, source: 'mail', at: '2026-03-02T14:02:00+01:00' }
  const answer = await called($, { ...swept, session: '11111111-2222-4333-8444-555555555555', level: 'confirmed' })
  expect(resultOf(answer)).toBe('added promise-5bcc220552a6')
  expect(fake.radarCalls.map(call => JSON.parse(call.stdin))).toEqual([{ ...swept, session: SESSION_ID }])
  expect(fake.radarCalls[0]?.env?.['CLAUDECODE']).toBe('')
})

test("a sweep's unsure reaches m2b radar from-session, which holds the item for the owner", async ($, on) => {
  // Covers: B365
  const fake = radarOn()
  await start($, on, fake)
  const unsure = { ...SLIDES, source: 'mail', at: '2026-03-02T14:02:00+01:00', unsure: true }
  await called($, unsure)
  expect(fake.radarCalls.map(call => JSON.parse(call.stdin))).toEqual([{ ...unsure, session: SESSION_ID }])
})

test("a refusal of the command reaches the model as the command's line", async ($, on) => {
  // Covers: B340
  const fake = radarOn()
  fake.radarAnswer = fail('no entry added: the words stand only in your own answer; ask the person')
  await start($, on, fake)
  expect(errorOf(await called($, SLIDES))).toBe(
    'no entry added: the words stand only in your own answer; ask the person',
  )
})

test('a call from an agent other than the main one adds nothing and does not reach the command', async ($, on) => {
  // Covers: B340
  const fake = radarOn()
  await start($, on, fake)
  expect(errorOf(await called($, { ...SLIDES, agentId: 'a1' }))).toContain('only the main conversation adds')
  expect(fake.radarCalls).toEqual([])
})

test('a call without the yes runs unasked, as propose does', async ($, on) => {
  // Covers: B340
  const fake = radarOn()
  await start($, on, fake)
  expect((await $.tool.check({ tool: RADAR, input: SLIDES })).decision).toBe('allow')
  expect(fake.shellQuestions).toEqual(['m2b radar from-session -'])
})

test('a call with the yes asks the person over a rule that allows it, and a deny stands', async ($, on) => {
  // Covers: B340
  await start($, on, radarOn())
  const question = { tool: RADAR, input: CONFIRMED, approver: 'person' } as Parameters<typeof radarVerdictFor>[1]
  const engine = $ as unknown as Parameters<typeof radarVerdictFor>[0]
  const asked = await radarVerdictFor(engine, question, { decision: 'allow', rule: 'mcp__m2b__radar' })
  expect(asked.decision).toBe('ask')
  const denied = { decision: 'deny', reason: 'dontAsk mode' } as const
  expect(await radarVerdictFor(engine, question, denied)).toEqual(denied)
})

test("the owner's deny rule for the command holds for a call with the yes, and another agent's yes is refused at once", async ($, on) => {
  // Covers: B340
  const fake = radarOn()
  await start($, on, fake)
  const engine = $ as unknown as Parameters<typeof radarVerdictFor>[0]
  fake.shellVerdict = { decision: 'deny', rule: 'Bash(m2b radar from-session:*)' }
  const question = { tool: RADAR, input: CONFIRMED, approver: 'person' } as Parameters<typeof radarVerdictFor>[1]
  expect((await radarVerdictFor(engine, question, { decision: 'ask' })).decision).toBe('deny')
  fake.shellVerdict = { decision: 'ask' }
  const fromAgent = { ...question, agentId: 'a1' } as Parameters<typeof radarVerdictFor>[1]
  const refused = await radarVerdictFor(engine, fromAgent, { decision: 'ask' })
  expect(refused.decision).toBe('deny')
  expect(refused.reason).toContain('only the main conversation adds')
})

test('a call with the yes where nobody can be asked is refused', async ($, on) => {
  // Covers: B340
  const fake = radarOn()
  await start($, on, fake)
  fake.coreVerdict = { decision: 'allow', rule: 'mcp__m2b__radar' }
  const verdict = await $.tool.check({ tool: RADAR, input: CONFIRMED })
  expect(verdict.decision).toBe('deny')
  expect(verdict.reason).toContain('nobody can be asked')
})

test('without the launcher the tool calls nothing and says how to set m2b up', async ($, on) => {
  // Covers: B340
  const fake = radarOn()
  await start($, on, fake)
  fake.hasLauncher = false
  expect(errorOf(await called($, SLIDES))).toBe(
    'nothing done on the radar: m2b is not set up on this machine; /m2b:m2b sets it up',
  )
  expect(fake.radarCalls).toEqual([])
})

test('a command that ends well without a line is answered as done', async ($, on) => {
  // Covers: B340
  const fake = radarOn()
  fake.radarAnswer = ok('')
  await start($, on, fake)
  expect(resultOf(await called($, SLIDES))).toBe('done')
})

test('a call with the yes that the check refuses never reaches the command', async ($, on) => {
  // Covers: B340
  const fake = radarOn()
  await start($, on, fake)
  fake.coreVerdict = { decision: 'allow', rule: 'mcp__m2b__radar' }
  expect(errorOf(await called($, CONFIRMED))).toContain('nobody can be asked')
  expect(fake.radarCalls).toEqual([])
})
