import { useCallback, useEffect, useRef, useState } from 'react'
import { api, type Ev, type RunState } from '@/api'

/** The state of one run: state.json over REST, events over SSE (replayed from the start, so a reload loses nothing). */
export function useRun(runId: string | null) {
  const [run, setRun] = useState<RunState | null>(null)
  const [events, setEvents] = useState<Ev[]>([])
  const [round, setRound] = useState(0)
  const timer = useRef<number | undefined>(undefined)

  const refresh = useCallback(() => {
    if (!runId) return
    api<RunState>(`/runs/${runId}`).then(setRun).catch(() => {})
  }, [runId])

  useEffect(() => {
    setRun(null)
    setEvents([])
    if (!runId) return
    refresh()
    const source = new EventSource(`/api/runs/${runId}/events`)
    const seen = new Set<number>()
    let batch: Ev[] = []
    let flush: number | undefined
    source.onmessage = (message) => {
      const event: Ev = JSON.parse(message.data)
      if (seen.has(event.seq)) return
      seen.add(event.seq)
      batch.push(event)
      flush ??= window.setTimeout(() => {
        const next = batch
        batch = []
        flush = undefined
        setEvents((old) => [...old, ...next])
        window.clearTimeout(timer.current)
        timer.current = window.setTimeout(() => setRound((r) => r + 1), 120)
      }, 60)
    }
    return () => {
      source.close()
      window.clearTimeout(flush)
    }
  }, [runId, refresh])

  // reread the state after each batch of events, and periodically while running
  useEffect(refresh, [round, refresh])
  useEffect(() => {
    if (!run?.active) return
    const id = window.setInterval(refresh, 1500)
    return () => window.clearInterval(id)
  }, [run?.active, refresh])

  return { run: run?.run_id === runId ? run : null, events, refresh }
}
