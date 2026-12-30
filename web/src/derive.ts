import type { Ev, RunState } from '@/api'

export type NodeState = 'idle' | 'run' | 'done' | 'you' | 'fail' | 'stop'

export type Ask = Ev & { question: string; data: { type: 'answer' | 'approve' | 'apply'; [key: string]: any } }

/** The question waiting for a person: the last ask event with no answer after it. */
export function pendingAsk(run: RunState | null, events: Ev[]): Ask | null {
  if (!run?.active) return null
  for (let i = events.length - 1; i >= 0; i--) {
    const e = events[i]
    if (e.kind === 'ask') return e as Ask
    if (e.kind === 'human' || e.kind === 'run_end' || e.kind === 'run_start') return null
  }
  return null
}

/** Tokens per step, counted from the last time that step started. */
export function stepTokens(run: RunState | null, events: Ev[]): Record<number, number> {
  const sum: Record<number, number> = {}
  for (const e of events) {
    if (e.kind === 'step_start') sum[e.step!] = 0
    else if (e.kind === 'model') sum[e.step!] = (sum[e.step!] ?? 0) + e.tokens
  }
  const kept = new Set(run?.steps.map((s) => s.n))
  return Object.fromEntries(Object.entries(sum).filter(([n]) => kept.has(Number(n))))
}

// nodes on the pipeline bar and the workflow step of each
export const NODES = [
  { id: 'repo', step: 1 }, { id: 'req', step: 2 }, { id: 'spec', step: 3 }, { id: 'tc', step: 4 }, { id: 'ok', step: 4 },
  { id: 'orch', step: 5 }, { id: 'code', step: 6 }, { id: 'pw', step: 7 }, { id: 'rev', step: 8 }, { id: 'out', step: 9 },
] as const

export function nodeState(id: string, step: number, run: RunState | null, events: Ev[]): NodeState {
  const entry = run?.steps.find((s) => s.n === step)
  if (id === 'pw' && (!entry || entry.status === 'running')) {
    // during the code step Playwright has already run as a check: show the latest result
    const code = run?.steps.find((s) => s.n === 6)
    const last = [...events].reverse().find((e) => e.kind === 'test' && e.version === 'after' && e.step === 6)
    if (code?.status === 'running' && last) return last.results.every((r: any) => r.passed) ? 'run' : 'fail'
  }
  if (!entry) return 'idle'
  if (entry.status === 'done') return 'done'
  if (!run!.active) return 'stop'
  const ask = pendingAsk(run, events)
  if (id === 'tc') return ask?.data.type === 'approve' ? 'done' : 'run'
  if (id === 'ok') return ask?.data.type === 'approve' ? 'you' : 'idle'
  return ask ? 'you' : 'run'
}

export const lastOf = (events: Ev[], match: (e: Ev) => boolean): Ev | undefined => {
  for (let i = events.length - 1; i >= 0; i--) if (match(events[i])) return events[i]
  return undefined
}
