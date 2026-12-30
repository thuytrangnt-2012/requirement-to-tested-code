import { useEffect, useRef, useState } from 'react'
import { cn } from '@/lib/utils'

export type LinkState = 'success' | 'running' | 'pending' | 'error'
export type FlowStyle = 'dot' | 'dash' | 'sweep' | 'chevrons'
type Point = [number, number]

const COLOR: Record<LinkState, string> = {
  success: 'text-link-done', running: 'text-link-run', pending: 'text-link-idle', error: 'text-link-error',
}
const reduced = () => matchMedia('(prefers-reduced-motion: reduce)').matches

/**
 * One link, drawn in an <svg>: a Bezier level at both ends (a straight line when both are at the same height)
 * with an arrowhead touching the target node. Only the running link moves, always towards the target.
 */
export function FlowLink({ from, to, state, flow = 'dot' }: { from: Point; to: Point; state: LinkState; flow?: FlowStyle }) {
  const [[x1, y1], [x2, y2]] = [from, to]
  const end = x2 - 8
  const mid = (x1 + end) / 2
  const path = `M${x1} ${y1}C${mid} ${y1} ${mid} ${y2} ${end} ${y2}`
  const running = state === 'running'
  const kind = running ? (reduced() ? 'dot' : flow) : null
  // chevrons: about 11px apart, moving 40px a second
  const length = Math.hypot(end - x1, y2 - y1)
  const count = Math.max(2, Math.floor(length / 11))
  const seconds = Math.max(0.6, length / 40)
  return (
    <g data-link={state} data-flow={kind ?? undefined} className={COLOR[state]} fill="none" stroke="currentColor"
      strokeWidth="3.5" strokeLinecap="round" strokeLinejoin="round">
      {!running && <path d={path} strokeDasharray={state === 'pending' ? '5 7' : undefined} strokeWidth={state === 'pending' ? 2.5 : undefined} />}
      {kind === 'dot' && (
        <>
          <path d={path} />
          {/* reduced motion: the dot rests in the middle of the link */}
          <circle r="5.5" strokeWidth="2" className="stroke-card" fill="currentColor"
            cx={reduced() ? mid : 0} cy={reduced() ? (y1 + y2) / 2 : 0}>
            {!reduced() && <animateMotion dur={`${Math.max(0.9, length / 70)}s`} repeatCount="indefinite" path={path} />}
          </circle>
        </>
      )}
      {kind === 'dash' && <path d={path} strokeDasharray="6 6" className="animate-[dash_0.6s_linear_infinite]" />}
      {kind === 'sweep' && (
        <>
          <path d={path} />
          <path d={path} pathLength={100} strokeDasharray="28 128" className="animate-[sweep_1.1s_linear_infinite] stroke-link-glint" />
        </>
      )}
      {kind === 'chevrons' && (
        <>
          <path d={path} strokeOpacity="0.2" />
          {Array.from({ length: count }, (_, i) => (
            <path key={i} d="M-2.5 -4L2 0L-2.5 4" strokeWidth="2">
              <animateMotion dur={`${seconds}s`} begin={`${(-i * seconds) / count}s`} repeatCount="indefinite" rotate="auto" path={path} />
            </path>
          ))}
        </>
      )}
      <path d={`M${x2} ${y2}l-10 -6v12z`} fill="currentColor" strokeWidth="1" />
    </g>
  )
}

/** A straight link that stretches over the gap between two nodes: it measures its own width, then draws. */
export function LineLink({ state, flow, className }: { state: LinkState; flow?: FlowStyle; className?: string }) {
  const box = useRef<SVGSVGElement>(null)
  const [width, setWidth] = useState(0)
  useEffect(() => {
    const observer = new ResizeObserver(([entry]) => setWidth(entry.contentRect.width))
    observer.observe(box.current!)
    return () => observer.disconnect()
  }, [])
  return (
    <svg ref={box} aria-hidden className={cn('h-3 overflow-visible', className)}>
      {width > 12 && <FlowLink from={[1, 6]} to={[width - 1, 6]} state={state} flow={flow} />}
    </svg>
  )
}
