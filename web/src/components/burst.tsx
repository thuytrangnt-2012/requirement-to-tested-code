import { cn } from '@/lib/utils'

// hand-drawn starburst: 10 rays of uneven length
const RAYS = [10, 7.5, 9.5, 8, 10.5, 7.5, 9, 8.5, 10, 7].map((length, i) => {
  const angle = (i * 36 - 90) * (Math.PI / 180)
  const at = (r: number) => `${(12 + r * Math.cos(angle)).toFixed(2)} ${(12 + r * Math.sin(angle)).toFixed(2)}`
  return `M${at(2.4)}L${at(length)}`
}).join('')

/** A step's icon; spins and pulses while `working`. */
export function Burst({ working, className }: { working?: boolean; className?: string }) {
  return (
    <svg viewBox="0 0 24 24" aria-hidden className={cn('size-4 shrink-0', working && 'animate-[burst_1.8s_ease-in-out_infinite]', className)}
      fill="none" stroke="currentColor" strokeWidth="2.5" strokeLinecap="round">
      <path d={RAYS} />
    </svg>
  )
}
