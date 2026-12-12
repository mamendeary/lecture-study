/** Antigravity quota left, in percent, from `agy usage`. Reset times in ms since the epoch. */
export type Usage = {
  geminiFive: number | null
  geminiFiveReset: number | null
  geminiWeek: number | null
  geminiWeekReset: number | null
  otherFive: number | null
  otherWeek: number | null
  checkedAt: number
}

/** The lecture run's live state, as lecture.py writes it to _progress.json (times in seconds since the epoch). */
export type Job = {
  title: string
  phase: string
  agents_total: number
  agents_running: number
  parts_done: number
  parts_total: number
  eta: number | null
  started: number
  updated: number
  tokens?: number
  finished?: number
  reason?: string
}

declare module 'claude-code' {
  interface PluginState {
    'lecture-study': { usage: Usage | null; job: Job | null; claudeAgents: number; now: number; hidden: boolean }
  }
}
