import { useEffect, useRef, useState } from 'react'
import { FlowLink, type FlowStyle } from '@/components/flow-link'
import { linkInto, StepNode } from '@/components/step-node'
import { Button } from '@/components/ui/button'
import { useI18n } from '@/i18n'
import { cn } from '@/lib/utils'

// Simulation page at #/demo: the same nodes and links as the app's step bar, clicked by hand to see each state.
type Status = 'idle' | 'run' | 'done' | 'fail'

const NAMES: Record<string, [string, string]> = {
  req: ['Yêu cầu', 'Requirement'], spec: ['Spec', 'Spec'], api: ['Code API', 'API code'], web: ['Code web', 'Web code'],
  merge: ['Gộp kết quả', 'Merge'], test: ['Kiểm thử', 'Test'], ship: ['Phát hành', 'Release'],
}
const LINEAR = [['req'], ['spec'], ['api'], ['web'], ['test'], ['ship']]
const BRANCHED = [['req'], ['spec'], ['api', 'web'], ['merge'], ['test'], ['ship']]
const STYLES: [FlowStyle, string, string][] = [['dot', 'Chấm chạy', 'Moving dot'], ['dash', 'Nét đứt chạy', 'Moving dashes'], ['sweep', 'Vệt sáng lướt', 'Light sweep'], ['chevrons', 'Mũi tên >>>', 'Chevrons >>>']]

const COLUMN = 104 // minimum width of a column; narrower than that scrolls sideways

export function PipelineDemo() {
  const { lang, setLang } = useI18n()
  const say = (vi: string, en: string) => (lang === 'vi' ? vi : en)
  const [branched, setBranched] = useState(false)
  const [flow, setFlow] = useState<FlowStyle>('dot')
  const [status, setStatus] = useState<Record<string, Status>>({})
  const [playing, setPlaying] = useState(false)
  const stages = branched ? BRANCHED : LINEAR
  const of = (id: string): Status => status[id] ?? 'idle'
  const running = stages.findIndex((stage) => stage.some((id) => of(id) === 'run'))
  const failed = Object.values(status).includes('fail')
  const finished = stages.every((stage) => stage.every((id) => of(id) === 'done'))
  const over = failed || finished

  const mark = (ids: string[], to: Status) => Object.fromEntries(ids.map((id) => [id, to]))
  // each click: the running link finishes and the next one starts
  const next = () => setStatus((old) => {
    const at = stages.findIndex((stage) => stage.some((id) => old[id] === 'run'))
    const coming = stages.findIndex((stage) => stage.every((id) => !old[id]))
    return { ...old, ...(at >= 0 ? mark(stages[at], 'done') : {}), ...(coming >= 0 ? mark(stages[coming], 'run') : {}) }
  })
  // fail the running link (the first one if nothing has run); with two branches one fails and the other finishes
  const fail = () => {
    const stage = stages[running >= 0 ? running : stages.findIndex((s) => s.every((id) => of(id) === 'idle'))]
    setStatus({ ...status, ...mark(stage.slice(0, -1), 'done'), [stage[stage.length - 1]]: 'fail' })
    setPlaying(false)
  }
  const reset = () => { setStatus({}); setPlaying(false) }

  useEffect(() => {
    if (!playing) return
    if (over) return setPlaying(false)
    const timer = window.setTimeout(next, running < 0 ? 0 : 1800)
    return () => window.clearTimeout(timer)
  }, [playing, status, over])

  const box = useRef<HTMLDivElement>(null)
  const [width, setWidth] = useState(0)
  useEffect(() => {
    const observer = new ResizeObserver(([entry]) => setWidth(entry.contentRect.width))
    observer.observe(box.current!)
    return () => observer.disconnect()
  }, [])

  const column = Math.max(COLUMN, width / stages.length)
  const height = branched ? 248 : 132
  const at = (stage: number, index: number): [number, number] =>
    [(stage + 0.5) * column, stages[stage].length > 1 ? 40 + index * 128 : branched ? 104 : 40]

  return (
    <div className="mx-auto flex min-h-full max-w-5xl flex-col justify-center gap-4 px-3 py-6">
      <header className="flex flex-wrap items-center justify-between gap-2">
        <div>
          <h1 className="text-lg font-semibold">{say('Mô phỏng pipeline', 'Pipeline simulation')}</h1>
          <a href="#/run" className="text-primary hover:underline">← {say('Về ứng dụng', 'Back to the app')}</a>
        </div>
        <Button variant="outline" size="sm" onClick={() => setLang(lang === 'vi' ? 'en' : 'vi')}>{lang === 'vi' ? 'ENG' : 'VIE'}</Button>
      </header>

      <div className="flex flex-wrap items-center gap-2 rounded-lg border bg-card p-2">
        <Button size="sm" data-testid="demo-next" disabled={over || playing} onClick={next}>{say('Bước tiếp theo', 'Next step')}</Button>
        <Button size="sm" variant="outline" data-testid="demo-auto" disabled={over} onClick={() => setPlaying(!playing)}>
          {playing ? say('Dừng tự chạy', 'Stop auto play') : say('Chạy tự động', 'Auto play')}
        </Button>
        <Button size="sm" variant="outline" data-testid="demo-fail" disabled={over} onClick={fail} className="text-bad">{say('Giả lập lỗi', 'Simulate error')}</Button>
        <Button size="sm" variant="ghost" data-testid="demo-reset" onClick={reset}>Reset</Button>
        <label className="ml-auto flex cursor-pointer items-center gap-2 text-[13px] font-medium">
          <input type="checkbox" data-testid="demo-branch" className="size-4 accent-primary" checked={branched}
            onChange={(e) => { setBranched(e.target.checked); reset() }} />
          {say('Phân nhánh 2 luồng', 'Two parallel branches')}
        </label>
      </div>

      <div ref={box} data-testid="demo-graph" className="overflow-x-auto rounded-lg border bg-card py-6">
        <div className="relative mx-auto" style={{ width: column * stages.length, height }}>
          <svg aria-hidden className="absolute inset-0 overflow-visible" width={column * stages.length} height={height}>
            {width > 0 && stages.slice(1).flatMap((stage, i) => stage.flatMap((id, j) => stages[i].map((source, k) => {
              const [x1, y1] = at(i, k)
              const [x2, y2] = at(i + 1, j)
              return <FlowLink key={`${source}-${id}`} from={[x1 + 24, y1]} to={[x2 - 24, y2]} state={linkInto(of(id))} flow={flow} />
            })))}
          </svg>
          {stages.map((stage, i) => stage.map((id, j) => {
            const [x, y] = at(i, j)
            return (
              <div key={id} data-testid={`demo-node-${id}`} data-state={of(id)} className="absolute w-24 text-center" style={{ left: x - 48, top: y - 20 }}>
                <StepNode state={of(id)} className="mx-auto mb-2" />
                <div className={cn('text-[13px] leading-tight font-semibold', of(id) === 'run' && 'text-run-text', of(id) === 'fail' && 'text-bad')}>
                  {say(...NAMES[id])}
                </div>
              </div>
            )
          }))}
        </div>
      </div>

      <div className="flex flex-wrap items-center justify-between gap-2">
        <p role="status" data-testid="demo-status" className={cn('font-medium', failed && 'text-bad')}>
          {failed ? say('Có lỗi, pipeline dừng.', 'Failed, the pipeline stopped.')
            : finished ? say('Đã xong mọi chặng.', 'All stages done.')
              : running < 0 ? say('Chưa chạy.', 'Not started.')
                : say(`Đang chạy chặng ${running + 1}/${stages.length}.`, `Running stage ${running + 1} of ${stages.length}.`)}
        </p>
        <div className="flex items-center gap-2 text-[13px]">
          <span className="text-muted-foreground">{say('Đường đang chạy', 'Running line')}</span>
          <div className="flex overflow-hidden rounded-lg border" role="group">
            {STYLES.map(([id, vi, en]) => (
              <button key={id} type="button" data-testid={`demo-flow-${id}`} aria-pressed={flow === id} onClick={() => setFlow(id)}
                className={cn('px-2.5 py-1 text-muted-foreground', flow === id && 'bg-primary text-primary-foreground')}>
                {say(vi, en)}
              </button>
            ))}
          </div>
        </div>
      </div>
    </div>
  )
}
