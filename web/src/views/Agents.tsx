import type { Ev, Meta, RunState } from '@/api'
import { Burst } from '@/components/burst'
import { lastOf, pendingAsk } from '@/derive'
import { useI18n, type Key } from '@/i18n'
import { eventLine } from '@/format'
import { cn } from '@/lib/utils'

/** Workers assigned by the orchestrator; a run with no plan yet (or an old record) shows one "Write code" box. */
function codeAgents(run: RunState | null) {
  const tasks: any[] = (run?.steps.find((s) => s.n === 5)?.output?.tasks ?? []).filter((w: any) => w.id)
  if (!tasks.length) return [{ actor: 'code', role: 'code', step: 6, name: 'aCode' as Key, arg: '' }]
  return tasks.map((w) => ({ actor: w.id as string, role: 'code', step: 6, name: 'aWorker' as Key, arg: w.id.replace('code:', '') as string }))
}

export function agentList(meta: Meta, run: RunState | null) {
  return [
    ...meta.repos.map((repo) => ({ actor: `repo:${repo}`, role: 'repo', step: 1, name: 'aRepo' as Key, arg: repo })),
    { actor: 'spec', role: 'spec', step: 3, name: 'aSpec' as Key, arg: '' },
    { actor: 'tc', role: 'tc', step: 4, name: 'aTc' as Key, arg: '' },
    { actor: 'orch', role: 'orch', step: 5, name: 'aOrch' as Key, arg: '' },
    ...codeAgents(run),
    { actor: 'review', role: 'rev', step: 8, name: 'aRev' as Key, arg: '' },
  ]
}

export function statusKey(run: RunState | null, events: Ev[]): Key {
  if (!run) return 'notStarted'
  if (run.active) {
    const ask = pendingAsk(run, events)
    return ask ? ({ answer: 'stWaitAnswer', approve: 'stWaitApprove', apply: 'stWaitApply' } as const)[ask.data.type] : 'running'
  }
  return run.status === 'done' ? 'stDone' : run.status === 'error' ? 'stError' : run.status === 'running' ? 'stInterrupted' : 'stStopped'
}

export function Agents({ meta, run, events }: { meta: Meta; run: RunState | null; events: Ev[] }) {
  const { t, num, sv } = useI18n()
  return (
    <div className="grid shrink-0 grid-cols-2 items-stretch gap-2 border-b bg-card px-3 py-1.5 sm:grid-cols-3 lg:flex lg:flex-wrap lg:px-5">
      <div className="col-span-full self-center text-xs leading-tight text-muted-foreground lg:w-28">
        <b className="block text-[13px] text-foreground">{t('status')}</b>
        <span data-testid="status">{t(statusKey(run, events))}</span>
      </div>
      {agentList(meta, run).map((agent) => {
        const mine = events.filter((e) => e.actor === agent.actor && (e.kind === 'model' || e.kind === 'tool'))
        const entry = run?.steps.find((s) => s.n === agent.step)
        const used = entry ? mine.reduce((a, e) => a + (e.tokens ?? 0), 0) : 0
        const choice = run?.config[agent.role] ?? meta.config[agent.role]
        const active = entry?.status === 'running' && run!.active
        const stopped = entry && entry.status !== 'done' && !active
        // workers run in parallel, each finishes at its own time
        const own = lastOf(events, (e) => e.kind === 'worker' && e.actor === agent.actor)?.status
        const finished = entry?.status === 'done' || (active && own === 'done')
        const last = lastOf(mine, (e) => e.kind === 'tool')
        const yours = active && pendingAsk(run, events) !== null
        const working = active && !yours && !finished && (agent.name !== 'aWorker' || own === 'start')
        const note = yours ? t('yourTurn') : finished ? t('done') : stopped ? t('paused')
          : working ? (last ? eventLine(last, t, sv).text : t('running')) : t('notCalled')
        return (
          <div key={agent.actor} className={cn('flex min-w-0 flex-1 items-center gap-2 rounded-lg border px-2 py-1 text-[11.5px] leading-snug lg:min-w-[124px]',
            working && 'animate-[chip_1.4s_ease-in-out_infinite] border-link-run bg-run-soft',
            yours && 'border-you bg-you-soft', stopped && 'border-bad bg-bad-soft')}>
            {working
              ? <Burst working className="size-4 text-spark" />
              : <i className={cn('mx-[3px] size-2 shrink-0 rounded-full bg-idle', yours && 'bg-you', finished && 'bg-ok', stopped && 'bg-bad')} />}
            <div className="min-w-0">
              <div className="truncate font-semibold">{t(agent.name, agent.arg.replace('sample-', ''))}</div>
              <div className="truncate text-muted-foreground tabular-nums">
                {meta.models[choice.model] ?? choice.model} · {num(used)}{choice.limit ? `/${num(choice.limit)}` : ''}
              </div>
              <div className={cn('truncate', working ? 'animate-[blink_1s_ease-in-out_infinite] font-semibold text-run-text' : 'text-muted-foreground')} title={note}>{note}</div>
            </div>
          </div>
        )
      })}
    </div>
  )
}
