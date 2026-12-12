import { atom, read, update } from 'claude-code'
import type { EngineInterface, Register } from 'claude-code'

import type { Job, Usage } from '../types'

const usage = atom({ plugin: 'lecture-study', key: 'usage' } as const, null)
const job = atom({ plugin: 'lecture-study', key: 'job' } as const, null)
const claudeAgents = atom({ plugin: 'lecture-study', key: 'claudeAgents' } as const, 0)
const now = atom({ plugin: 'lecture-study', key: 'now' } as const, 0)
const hidden = atom({ plugin: 'lecture-study', key: 'hidden' } as const, false)

// shortcut: default install locations; make them plugin options if someone's differ
async function home($: EngineInterface): Promise<string> {
  return ((await $.env.get('USERPROFILE')) ?? (await $.env.get('HOME')) ?? '').replace(/\\/g, '/')
}
const ACTIVE = ['download', 'cutting', 'gemini']
const STALE_S = 20 * 60 // a run silent this long was stopped without saying so

/** `agy usage` lines: group<TAB>limit<TAB>NN%<TAB>reset-time */
export function parseUsage(stdout: string, at: number): Usage {
  const u: Usage = { geminiFive: null, geminiFiveReset: null, geminiWeek: null, geminiWeekReset: null,
    otherFive: null, otherWeek: null, checkedAt: at }
  for (const line of stdout.split(/\r?\n/)) {
    const [group = '', limit = '', pct = '', reset = ''] = line.split('\t')
    if (!pct) continue
    const left = parseInt(pct, 10)
    const resetMs = reset ? Date.parse(reset.trim()) : NaN
    const isGemini = group.startsWith('Gemini')
    if (/Five Hour/i.test(limit)) {
      if (isGemini) { u.geminiFive = left; u.geminiFiveReset = isNaN(resetMs) ? null : resetMs } else u.otherFive = left
    } else if (/Weekly/i.test(limit)) {
      if (isGemini) { u.geminiWeek = left; u.geminiWeekReset = isNaN(resetMs) ? null : resetMs } else u.otherWeek = left
    }
  }
  return u
}

export function duration(seconds: number): string {
  const s = Math.max(0, Math.round(seconds))
  if (s >= 3600) return `${Math.floor(s / 3600)}h${String(Math.floor((s % 3600) / 60)).padStart(2, '0')}m`
  return `${Math.floor(s / 60)}:${String(s % 60).padStart(2, '0')}`
}

/** How long until a limit resets: `22m`, `3h05m`, `1d 4h`. */
export function until(seconds: number): string {
  const m = Math.max(1, Math.ceil(seconds / 60))
  if (m < 60) return `${m}m`
  if (m < 24 * 60) return `${Math.floor(m / 60)}h${String(m % 60).padStart(2, '0')}m`
  return `${Math.floor(m / 1440)}d ${Math.floor((m % 1440) / 60)}h`
}

/** ` · back in 22m` after a limit that is in use; nothing when it is full or the reset time is unknown. */
function backIn(left: number | null, reset: number | null, now: number): string {
  return reset && left !== null && left < 100 ? ` · back in ${until((reset - now) / 1000)}` : ''
}

let lastPhase = ''

async function refreshUsage($: EngineInterface) {
  try {
    if (await $.store.get('hidden')) return // nobody is looking: don't start agy
    const agy = `${await home($)}/.gemini/bin/agy.exe`
    // agy.exe is a console program: started directly from the app, Windows flashes a black window.
    // pythonw has no window and starts agy with CREATE_NO_WINDOW (0x08000000).
    const windowless = `import subprocess,sys;r=subprocess.run(sys.argv[1:],capture_output=True,text=True,creationflags=0x08000000);sys.stdout.write(r.stdout);sys.exit(r.returncode)`
    const r = await $.process.run(['pythonw', '-c', windowless, agy, 'usage']).catch(() => $.process.run([agy, 'usage']))
    if (r.exitCode === 0) await update($, usage, () => parseUsage(r.stdout, Date.now()))
  } catch { /* Antigravity missing or signed out: keep the last reading */ }
}

async function poll($: EngineInterface) {
  await update($, now, () => Date.now())
  try {
    const isHidden = (await $.store.get('hidden')) === true // saved by /ui, maybe in another session
    await update($, hidden, () => isHidden)
  } catch { /* keep the bar as it is */ }
  try {
    const j = JSON.parse(await $.fs.read(`${await home($)}/Documents/Lecture Notes/_progress.json`)) as Job
    await update($, job, () => j)
    if (lastPhase && ACTIVE.includes(lastPhase) && !ACTIVE.includes(j.phase)) void refreshUsage($) // a run just ended
    lastPhase = j.phase
  } catch { /* no run yet, or caught mid-write */ }
  try {
    const agents = await $.agent.list()
    const running = agents.filter(a => a.status === 'running' || a.status === 'pending').length
    await update($, claudeAgents, () => running)
  } catch { /* agent list unavailable on this surface */ }
}

export const register: Register = on => {
  on('session.start', async ($, e, next) => {
    const result = await next(e)
    void refreshUsage($)
    void poll($)
    $.clock.every(3000, () => void poll($))
    $.clock.every(5 * 60_000, () => void refreshUsage($))
    await $.command.register({ name: 'ui', description: 'Hide or show the lecture bar above the prompt', immediate: true })
    return result
  })

  on('command.run', { command: 'ui' }, async $ => {
    const hide = (await $.store.get('hidden')) !== true
    await $.store.set('hidden', hide)
    await update($, hidden, () => hide)
    if (!hide) void refreshUsage($)
    return { text: hide ? 'Bar hidden. Type /ui to bring it back.' : 'Bar shown. Type /ui to hide it.' }
  })

  on('ui.render', { component: 'AbovePrompt' }, async ($, e, next) => {
    if (e.props.hasSurvey || (await read($, hidden))) return next(e)
    const u = await read($, usage)
    const j = await read($, job)
    const helpers = await read($, claudeAgents)
    const t = (await read($, now)) || Date.now()
    const { Box, Text, Button } = $.ui.resolve(e)

    const cell = (label: string, value: string, sub: string, color?: string) => (
      <Box flexDirection="column" marginRight={3}>
        <Text dimColor>{label}</Text>
        <Text bold color={color}>{value}</Text>
        <Text dimColor>{sub}</Text>
      </Box>
    )

    // 1. Antigravity usage
    const five = u?.geminiFive ?? null
    const usageCell = cell(
      'antigravity (gemini)',
      five === null ? '...' : `${five}% · 5h` + backIn(five, u?.geminiFiveReset ?? null, t),
      u == null ? 'checking' : `${u.geminiWeek ?? '?'}% wk` + backIn(u.geminiWeek, u.geminiWeekReset, t),
      five === null ? undefined : five <= 10 ? 'error' : five <= 30 ? 'warning' : 'success',
    )

    // 2. agents and 3. ETA for the run at hand
    const nowS = t / 1000
    const isActive = j !== null && ACTIVE.includes(j.phase) && nowS - j.updated < STALE_S
    const justEnded = j !== null && !isActive && nowS - (j.finished ?? j.updated) < 15 * 60
    const geminiAgents = isActive && j.phase === 'gemini' ? j.agents_running : 0
    const agentsCell = cell(
      'agents',
      `${geminiAgents + helpers}`,
      geminiAgents ? `${geminiAgents}/${j!.agents_total} gemini` + (helpers ? ` · ${helpers} claude` : '')
        : helpers ? `${helpers} claude` : 'none',
    )
    const left = isActive && j.eta ? j.eta - nowS : null
    const etaCell = cell(
      'eta',
      !isActive ? '-' : left === null ? '...' : left > 0 ? duration(left) : 'any moment',
      isActive ? `${j.phase}${j.parts_total ? ` · ${j.parts_done}/${j.parts_total} parts` : ''}` : 'idle',
    )
    const taskCell = cell(
      isActive ? 'working on' : justEnded ? (j.phase === 'failed' ? 'failed' : 'finished') : 'lecture',
      isActive || justEnded ? j!.title.slice(0, 34) : 'none running',
      justEnded && j!.phase === 'failed' ? (j!.reason ?? '').slice(0, 40)
        : j?.tokens ? `${Math.round(j.tokens / 1000)}k tokens` : '',
      justEnded && j!.phase === 'failed' ? 'error' : undefined,
    )

    return (
      <Box flexDirection="row" paddingX={1}>
        {usageCell}
        {agentsCell}
        {etaCell}
        {taskCell}
        <Button key="refresh" label="Refresh" onPress={() => { void refreshUsage($); void poll($) }} />
      </Box>
    )
  })
}
