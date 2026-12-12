import { expect, test } from 'claude-code/testing'

import { duration, parseUsage, until } from './register'

test('agy usage output is read into both meters', async () => {
  const out = [
    'Gemini Models\tWeekly Limit Remaining\t54%\t2026-12-13T01:55:26Z',
    'Gemini Models\tFive Hour Limit Remaining\t85%\t2026-12-11T20:45:01Z',
    'Claude and GPT models\tWeekly Limit Remaining\t97%\t2026-12-18T06:54:36Z',
    'Claude and GPT models\tFive Hour Limit Remaining\t100%',
  ].join('\r\n')
  const u = parseUsage(out, 1)

  expect(u.geminiFive).toBe(85)
  expect(u.geminiWeek).toBe(54)
  expect(u.geminiFiveReset).toBe(Date.parse('2026-12-11T20:45:01Z'))
  expect(u.otherFive).toBe(100)
  expect(u.otherWeek).toBe(97)
})

test('ETA reads as m:ss under an hour and XhYYm above', async () => {
  expect(duration(95)).toBe('1:35')
  expect(duration(-5)).toBe('0:00')
  expect(duration(7800)).toBe('2h10m')
})

test('reset times read as minutes, hours or days', async () => {
  expect(until(21 * 60 + 59)).toBe('22m')
  expect(until(3 * 3600 + 5 * 60)).toBe('3h05m')
  expect(until(28 * 3600)).toBe('1d 4h')
  expect(until(-10)).toBe('1m')
})

test('/ui hides the bar, remembers it, and brings it back', async ($, on) => {
  const saved = new Map<string, unknown>()
  on('store.get', (_, e) => ({ value: saved.get(e.key) }))
  on('store.set', (_, e) => { saved.set(e.key, e.value); return { value: undefined } })
  on('env.get', () => ({ value: 'C:/Users/me' }))
  on('process.run', () => ({ value: { exitCode: 1, stdout: '', stderr: '' } }))
  on('ui.render', ($, e) => { const { Text } = $.ui.resolve(e); return <Text>engine</Text> })
  const isBarShown = async () => {
    const ui = await $.ui.mount({ plugin: 'lecture-study', component: 'AbovePrompt', surface: 'desktop', props: { hasSurvey: false } } as never)
    const found = await ui.find({ type: 'Text', text: /antigravity/ })
    await ui.unmount()
    return found !== undefined && found !== null
  }

  expect(await isBarShown()).toBe(true)
  await $.command.run({ command: 'ui' })
  expect(saved.get('hidden')).toBe(true)
  expect(await isBarShown()).toBe(false)
  await $.command.run({ command: 'ui' })
  expect(saved.get('hidden')).toBe(false)
  expect(await isBarShown()).toBe(true)
})
