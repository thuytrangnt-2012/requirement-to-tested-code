import { Check, LoaderCircle, Pause, User, X } from 'lucide-react'
import { Burst } from '@/components/burst'
import type { LinkState } from '@/components/flow-link'
import type { NodeState } from '@/derive'
import { cn } from '@/lib/utils'

const CIRCLE: Record<NodeState, string> = {
  idle: 'border-link-idle bg-card text-spark/40', run: 'border-link-run bg-run-soft text-spark',
  done: 'border-link-done bg-ok-soft text-spark', you: 'border-you bg-you-soft text-spark',
  fail: 'border-link-error bg-bad-soft text-bad', stop: 'border-link-error bg-bad-soft text-bad',
}
// badge in the lower corner: state is not shown by colour alone
const BADGE = {
  idle: null, run: [LoaderCircle, 'bg-link-run', 'animate-spin'], done: [Check, 'bg-link-done', ''], you: [User, 'bg-you', ''],
  fail: [X, 'bg-link-error', ''], stop: [Pause, 'bg-link-error', ''],
} as const

/** The link entering a node carries that node's state. */
export const linkInto = (state: NodeState): LinkState =>
  state === 'run' ? 'running' : state === 'idle' ? 'pending' : state === 'fail' || state === 'stop' ? 'error' : 'success'

/** A 40px round node with a 3px border, icon in the middle, badge in the lower corner. */
export function StepNode({ state, className }: { state: NodeState; className?: string }) {
  const badge = BADGE[state]
  const Mark = badge?.[0]
  return (
    <span className={cn('relative grid size-10 place-items-center rounded-full border-[3px]', CIRCLE[state], className)}>
      {state === 'run' && (
        <svg aria-hidden viewBox="0 0 52 52" className="pointer-events-none absolute -inset-[9px] size-[52px] text-link-run">
          <circle cx="26" cy="26" r="24.5" fill="none" stroke="currentColor" strokeWidth="1.5" strokeDasharray="3 4.7" opacity="0.6"
            className="origin-center animate-[ring_6s_linear_infinite]" />
          <circle cx="26" cy="26" r="24.5" fill="none" stroke="currentColor" strokeWidth="3" strokeLinecap="round" pathLength={100}
            strokeDasharray="28 72" className="origin-center animate-[ring_1.1s_linear_infinite]" />
        </svg>
      )}
      <Burst working={state === 'run'} className="size-6" />
      {badge && Mark && (
        <i data-badge={state} className={cn('absolute -right-1.5 -bottom-1.5 grid size-4 place-items-center rounded-full border border-card text-card', badge[1])}>
          <Mark className={cn('size-3', badge[2])} strokeWidth={3.2} />
        </i>
      )}
    </span>
  )
}
