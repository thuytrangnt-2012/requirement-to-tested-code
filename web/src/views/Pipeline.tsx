import { useEffect, useRef } from 'react'
import type { Ev, Meta, RunState } from '@/api'
import { LineLink } from '@/components/flow-link'
import { linkInto, StepNode } from '@/components/step-node'
import { NODES, nodeState, stepTokens } from '@/derive'
import { useI18n, type Key } from '@/i18n'
import { cn } from '@/lib/utils'

const NAMES: Record<string, [Key, Key, string]> = {
  repo: ['nRepo', 'kAgents', 'agent'], req: ['nReq', 'kHuman', 'human'], spec: ['nSpec', 'kModel', ''], tc: ['nTc', 'kModel', ''],
  ok: ['nOk', 'kHuman', 'human'], orch: ['nOrch', 'kOrch', 'agent'], code: ['nCode', 'kWorker', 'agent'], pw: ['nPw', 'kCode', ''],
  rev: ['nRev', 'kSub', 'agent'], out: ['nOut', 'kHuman', 'human'],
}

export function Pipeline({ meta, run, events }: { meta: Meta; run: RunState | null; events: Ev[] }) {
  const { t, num } = useI18n()
  const tokens = stepTokens(run, events)
  const total = run?.tokens ?? 0
  const cap = run?.max_tokens ?? meta.max_tokens
  const lost = total - Object.values(tokens).reduce((a, b) => a + b, 0)
  const workers = run?.steps.find((s) => s.n === 5)?.output?.tasks?.length ?? 0
  // narrow screens: the step bar scrolls sideways and brings the step needing attention to the middle
  const strip = useRef<HTMLOListElement>(null)
  const focus = NODES.findIndex(({ id, step }) => ['run', 'you', 'stop', 'fail'].includes(nodeState(id, step, run, events)))
  useEffect(() => {
    const list = strip.current
    const item = list?.children[focus] as HTMLElement | undefined
    if (list && item) list.scrollLeft = item.offsetLeft - (list.clientWidth - item.clientWidth) / 2
  }, [focus])
  return (
    <div className="flex shrink-0 flex-col border-b bg-card px-3 pb-2 lg:flex-row lg:px-5 lg:pt-2.5">
      <ol ref={strip} className="relative flex min-w-0 flex-1 overflow-x-auto pt-4 pb-1 lg:overflow-visible lg:p-0">
        {NODES.map(({ id, step }, index) => {
          const state = nodeState(id, step, run, events)
          const [name, kind, tone] = NAMES[id]
          const entry = run?.steps.find((s) => s.n === step)
          // two nodes sharing one step show its numbers in one place only
          const counts = id !== 'ok' && id !== 'pw' && state === 'done'
          const note = counts
            ? `${t('tokens', num(tokens[step] ?? 0))}${entry?.seconds ? ` · ${Math.round(entry.seconds)}s` : ''}`
            : t(state === 'you' ? 'yourTurn' : state === 'run' ? 'running' : state === 'stop' ? 'paused' : state === 'done' ? 'done' : state === 'fail' ? 'fail' : 'waiting')
          return (
            <li key={id} data-testid={`node-${id}`} data-state={state} className="relative min-w-[92px] flex-1 text-center lg:min-w-0">
              {index > 0 && <LineLink state={linkInto(state)} className="absolute top-3.5 right-[calc(50%+23px)] w-[calc(100%-46px)]" />}
              <StepNode state={state} className="mx-auto mb-1.5" />
              <div className={cn('text-[13px] leading-tight font-semibold', state === 'run' && 'text-run-text', state === 'you' && 'text-you')}>{t(name)}</div>
              <div className={cn('my-0.5 inline-block rounded-[5px] px-1.5 text-[11px]',
                tone === 'agent' ? 'bg-accent font-semibold text-primary' : tone === 'human' ? 'bg-you-soft text-you' : 'bg-muted text-muted-foreground')}>
                {t(kind, kind === 'kWorker' ? (workers ? ` ×${workers}` : '') : meta.repos.length)}
              </div>
              <div className={cn('text-xs tabular-nums', state === 'run' ? 'animate-[blink_1s_ease-in-out_infinite] font-semibold text-run-text' : 'text-muted-foreground')}>{note}</div>
            </li>
          )
        })}
      </ol>
      <div className="mt-1 shrink-0 border-t pt-2 lg:mt-0 lg:ml-2 lg:w-40 lg:border-t-0 lg:border-l lg:pt-0 lg:pl-4">
        <div className="text-xs text-muted-foreground">{t('totalTokens')}</div>
        <b className="text-[22px] leading-tight tabular-nums" data-testid="total-tokens">{num(total)}</b>
        <div className="my-1 h-1.5 overflow-hidden rounded-full bg-muted">
          <i className={cn('block h-full', total >= cap ? 'bg-bad' : 'bg-primary')} style={{ width: `${Math.min(100, (100 * total) / cap)}%` }} />
        </div>
        <div className="text-xs leading-tight text-muted-foreground">{t('cap', num(cap))}</div>
        {lost > 0 && <div className="text-xs leading-tight text-muted-foreground">{t('lost', num(lost))}</div>}
      </div>
    </div>
  )
}
