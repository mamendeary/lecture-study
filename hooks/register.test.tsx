import { expect, test } from 'claude-code/testing'

import { duration, parseUsage } from './register'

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
