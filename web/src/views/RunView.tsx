import { useEffect, useRef, useState } from 'react'
import { api, fileUrl, type Config, type Ev, type Meta, type RunState } from '@/api'
import { Burst } from '@/components/burst'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Textarea } from '@/components/ui/textarea'
import { pendingAsk, stepTokens, type Ask } from '@/derive'
import { eventLine } from '@/format'
import { useI18n, type Key } from '@/i18n'
import { cn } from '@/lib/utils'
import { Evidence } from '@/views/Evidence'
import { Cite, ConfigTable, Grid, Muted, Panel, ROLE_KEYS, Verdict } from '@/views/shared'

type Props = {
  meta: Meta; run: RunState | null; events: Ev[]; config: Config; maxTokens: number
  onStarted: (id: string) => void; onFresh: () => void; onError: (message: string) => void; refresh: () => void
  onConfig: (c: Config) => void
}

export function RunView(props: Props) {
  const { run, events } = props
  if (!run) return <NewRun {...props} />
  const ask = pendingAsk(run, events)
  if (ask?.data.type === 'answer') return <Questions {...props} run={run} ask={ask} />
  if (ask?.data.type === 'approve') return <Approve {...props} run={run} ask={ask} />
  if (ask?.data.type === 'apply') return <Apply {...props} run={run} ask={ask} />
  if (run.active) return <Live meta={props.meta} run={run} events={events} />
  if (run.status === 'done') return <Finished {...props} run={run} />
  return <Stopped {...props} run={run} />
}

function NewRun({ meta, config, maxTokens, onStarted, onError, onConfig }: Props) {
  const { t } = useI18n()
  const [request, setRequest] = useState('')
  const [busy, setBusy] = useState(false)
  const start = async () => {
    setBusy(true)
    try {
      const { run_id } = await api<{ run_id: string }>('/runs', { request, max_tokens: maxTokens, config })
      onStarted(run_id)
    } catch (error) {
      onError((error as Error).message)
      setBusy(false)
    }
  }
  return (
    <Panel title={t('newRun')} className="mx-auto mt-8 w-full max-w-3xl">
      <label htmlFor="request" className="sr-only">{t('reqLabel')}</label>
      <Textarea id="request" data-testid="request" className="min-h-24 text-base" value={request} placeholder={t('reqExample')}
        onChange={(e) => setRequest(e.target.value)} />
      <Complexity meta={meta} request={request} config={config} onConfig={onConfig} />
      <div className="flex flex-wrap items-center justify-between gap-3">
        <Muted>{t('useRepos', meta.repos.join(', '))}</Muted>
        <div className="flex gap-2">
          <Button variant="outline" onClick={() => setRequest(t('reqExample'))}>{t('useExample')}</Button>
          <Button data-testid="start" disabled={busy || request.trim().length < 3} onClick={start}>{t('start')}</Button>
        </div>
      </div>
    </Panel>
  )
}

/** Code scores complexity while typing, at no token cost; the suggestion applies only when the person clicks. */
function Complexity({ meta, request, config, onConfig }: { meta: Meta; request: string; config: Config; onConfig: (c: Config) => void }) {
  const { t } = useI18n()
  const [found, setFound] = useState<any>(null)
  useEffect(() => {
    if (request.trim().length < 3) return setFound(null)
    const timer = window.setTimeout(() => api('/assess', { request }).then(setFound).catch(() => setFound(null)), 300)
    return () => window.clearTimeout(timer)
  }, [request])
  if (!found) return null
  const roles = Object.keys(found.config)
  const applied = roles.every((r) => config[r]?.model === found.config[r].model && config[r]?.effort === found.config[r].effort)
  const apply = () => onConfig(Object.fromEntries(Object.entries(config).map(([r, c]) => [r, { ...c, ...found.config[r] }])))
  const shown = (s: any) => typeof s.value === 'boolean' ? t(s.value ? 'yes' : 'no') : s.value
  return (
    <div data-testid="complexity" className="space-y-2 rounded-lg border px-3 py-2">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <span>{t('complexity')}: <b>{t(`level_${found.level}` as Key)}</b> ({found.score}/{found.max})</span>
        <Button variant="outline" size="sm" data-testid="use-suggestion" disabled={applied} onClick={apply}>{t(applied ? 'suggestionOn' : 'useSuggestion')}</Button>
      </div>
      <details>
        <summary className="text-muted-foreground">{t('why')}</summary>
        <Grid head={[t('signal'), t('found'), t('points')]} rows={found.signals.map((s: any) => [t(`sig_${s.key}` as Key), shown(s), s.points])} />
        <Grid head={[t('step'), t('suggested'), 'Effort']} rows={roles.map((r) => [t(ROLE_KEYS[r][0]), meta.models[found.config[r].model] ?? found.config[r].model, found.config[r].effort])} />
      </details>
    </div>
  )
}

function useAnswer(run: RunState, ask: Ask, onError: (m: string) => void, refresh: () => void) {
  return (answer: string) =>
    api(`/runs/${run.run_id}/answer`, { seq: ask.seq, answer }).then(refresh).catch((e: Error) => onError(e.message))
}

// answers chosen ahead for questions the server has not asked yet
const chosenAhead = new Map<string, string>()

function Questions({ run, ask, onError, refresh }: Props & { run: RunState; ask: Ask }) {
  const { t, sv } = useI18n()
  const send = useAnswer(run, ask, onError, refresh)
  const { requirements, questions, id: current } = ask.data
  const [picked, setPicked] = useState<Record<string, string>>({})
  const answered = new Set<string>(questions.slice(0, questions.findIndex((q: any) => q.id === current)).map((q: any) => q.id))
  const open = questions.filter((q: any) => !answered.has(q.id))
  const ready = open.every((q: any) => picked[q.id]?.trim())
  const sent = useRef(0)

  useEffect(() => {
    const waiting = chosenAhead.get(`${run.run_id}:${current}`)
    if (waiting && sent.current !== ask.seq) {
      sent.current = ask.seq
      chosenAhead.delete(`${run.run_id}:${current}`)
      send(waiting)
    }
  }, [ask.seq])

  const submit = () => {
    for (const q of open) if (q.id !== current) chosenAhead.set(`${run.run_id}:${q.id}`, picked[q.id].trim())
    send(picked[current].trim())
  }
  return (
    <div className="grid grid-cols-1 items-start gap-3.5 lg:grid-cols-2">
      <Panel title={t('spec')}>
        <ul>
          {requirements.map((r: any) => (
            <li key={r.id} className="border-b py-2"><b className="inline-block w-10">{r.id}</b>{sv(r.text)}{r.quote && <Cite>{r.file}:{r.line}</Cite>}</li>
          ))}
          {questions.map((q: any) => (
            <li key={q.id} className="border-b py-2"><b className="inline-block w-10">{q.id}</b>
              <span className="font-semibold text-you">{q.question} {answered.has(q.id) ? t('answered') : t('waitAnswer')}</span></li>
          ))}
        </ul>
      </Panel>
      <Panel title={t('missing')}>
        {open.map((q: any) => (
          <fieldset key={q.id} data-testid={`question-${q.id}`} className="min-w-0 space-y-1.5">
            <legend className="font-medium">{q.id}. {q.question}
              <Cite tone="you">{t('convention', ask.data.docs[q.id]?.join(', ') || t('notFound'))}</Cite></legend>
            <div className="flex flex-wrap gap-2">
              {q.options.map((option: string) => (
                <Button key={option} variant="outline" size="sm" aria-pressed={picked[q.id] === option}
                  className={cn('h-auto min-h-8 max-w-full shrink whitespace-normal py-1 text-left', picked[q.id] === option && 'border-primary bg-accent font-semibold text-primary')}
                  onClick={() => setPicked({ ...picked, [q.id]: option })}>{option}</Button>
              ))}
            </div>
            <Input aria-label={`${t('other')} ${q.id}`} placeholder={t('other')} value={q.options.includes(picked[q.id]) ? '' : picked[q.id] ?? ''}
              onChange={(e) => setPicked({ ...picked, [q.id]: e.target.value })} />
          </fieldset>
        ))}
        <div className="flex justify-end"><Button data-testid="send" disabled={!ready} onClick={submit}>{t('send')}</Button></div>
      </Panel>
    </div>
  )
}

export function steps(t: ReturnType<typeof useI18n>['t'], c: any): string {
  if (!c.steps.length) return t('apiOnly')
  const parts = c.steps.map((s: any) => s.action === 'advance' ? t('advance', s.minutes) : `${s.email} / ${s.password} ×${s.times ?? 1}`)
  return `${parts.join('; ')} → "${c.message}"`
}

function Approve({ run, ask, onError, refresh }: Props & { run: RunState; ask: Ask }) {
  const { t } = useI18n()
  const send = useAnswer(run, ask, onError, refresh)
  return (
    <Panel title={t('cases')}>
      <Grid head={[t('id'), t('requirement'), t('scenario'), t('expected'), t('onPage')]}
        rows={ask.data.cases.map((c: any) => [c.id, c.requirement, c.scenario, c.expected,
          <span className="text-[12.5px] text-muted-foreground">{steps(t, c)}</span>])} />
      <details className="rounded-lg border px-3 py-2">
        <summary className="font-medium">{t('testFile')}: {ask.data.test_path}</summary>
        <pre className="mt-2 max-h-96 overflow-auto font-mono text-xs">{ask.data.test_file}</pre>
      </details>
      <div className="flex flex-wrap items-center justify-between gap-3">
        <span className="font-semibold text-you">{t('notApproved')}</span>
        <div className="flex flex-wrap justify-end gap-2">
          <Button variant="outline" data-testid="reject" onClick={() => send('n')}>{t('reject')}</Button>
          <Button data-testid="approve" onClick={() => send('y')}>{t('approve')}</Button>
        </div>
      </div>
    </Panel>
  )
}

export function Diff({ run }: { run: RunState }) {
  const [text, setText] = useState('')
  useEffect(() => {
    if (run.files.includes('diff.patch')) fetch(fileUrl(run.run_id, 'diff.patch')).then((r) => r.text()).then(setText)
  }, [run.run_id, run.files.includes('diff.patch')])
  return (
    <pre className="max-h-96 overflow-auto rounded-lg border bg-code px-3 py-2 font-mono text-xs leading-relaxed">
      {text.split('\n').map((line, i) => (
        <div key={i} className={line.startsWith('+') ? 'text-ok' : line.startsWith('-') ? 'text-bad' : ''}>{line || ' '}</div>
      ))}
    </pre>
  )
}

const SEVERITY: Record<string, Key> = { high: 'sevHigh', medium: 'sevMid', low: 'sevLow' }

function ReviewNotes({ run }: { run: RunState }) {
  const { t } = useI18n()
  const review = run.steps.find((s) => s.n === 8)?.output
  if (!review) return null
  return (
    <Panel title={t('review')}>
      <p>{review.verdict}</p>
      {review.findings.length
        ? <Grid head={[t('severity'), t('file'), t('comment')]} rows={review.findings.map((f: any) => [
            <span className={cn('rounded-[5px] px-2 text-xs font-semibold', f.severity === 'high' ? 'bg-bad-soft text-bad' : f.severity === 'medium' ? 'bg-you-soft text-you' : 'bg-muted text-muted-foreground')}>{t(SEVERITY[f.severity] ?? 'sevLow')}</span>,
            <span className="font-mono text-xs">{f.file}</span>, f.comment])} />
        : <Muted>{t('noFindings')}</Muted>}
    </Panel>
  )
}

export function Downloads({ run }: { run: RunState }) {
  const { t } = useI18n()
  const files: [string, Key][] = [['report.docx', 'report'], ['test-cases.xlsx', 'sheets'], ['diff.patch', 'patch']]
  return (
    <div className="flex flex-wrap gap-2">
      {files.filter(([name]) => run.files.includes(name)).map(([name, label]) => (
        <Button key={name} variant="outline" asChild><a href={fileUrl(run.run_id, name)} download data-testid={`file-${name}`}>{t(label)}</a></Button>
      ))}
    </div>
  )
}

function Apply({ run, ask, onError, refresh }: Props & { run: RunState; ask: Ask }) {
  const { t, sv } = useI18n()
  const send = useAnswer(run, ask, onError, refresh)
  return (
    <div className="space-y-3.5">
      <Evidence run={run} />
      <ReviewNotes run={run} />
      <Panel title={t('diff')}>
        <Diff run={run} />
        <Downloads run={run} />
        {ask.data.warning && <p className="font-semibold text-bad">{sv(ask.data.warning)}</p>}
        <div className="flex justify-end gap-2">
          <Button variant="outline" data-testid="skip-apply" onClick={() => send('n')}>{t('skipApply')}</Button>
          <Button data-testid="apply" onClick={() => send('y')}>{t('apply')}</Button>
        </div>
      </Panel>
    </div>
  )
}

export function Events({ events, className }: { events: Ev[]; className?: string }) {
  const { t, sv } = useI18n()
  const box = useRef<HTMLDivElement>(null)
  const shown = events.filter((e) => e.kind !== 'ask')
  useEffect(() => { box.current?.scrollTo({ top: box.current.scrollHeight }) }, [shown.length])
  return (
    <div ref={box} data-testid="events" className={cn('overflow-auto font-mono text-[12.5px] leading-7', className)}>
      {shown.length === 0 && <span className="text-muted-foreground">{t('nothingYet')}</span>}
      {shown.map((e) => {
        const line = eventLine(e, t, sv)
        return <div key={e.seq} data-kind={e.kind} className={cn('break-words', line.bad && 'font-bold text-bad')}>[{line.actor}] {line.text}</div>
      })}
    </div>
  )
}

function Live({ meta, run, events }: { meta: Meta; run: RunState; events: Ev[] }) {
  const { t } = useI18n()
  const step = run.steps.at(-1)?.n ?? 0
  const limits = meta.limits
  return (
    <div className="grid grid-cols-1 gap-3.5 lg:h-full lg:min-h-0 lg:grid-cols-[1.9fr_1fr]">
      <Panel className="min-h-0" title={
        <span className="flex items-center gap-2 text-run-text">
          <Burst working className="text-spark" /> <span className="animate-[blink_1.2s_ease-in-out_infinite]">{t('live')}: {t(`step${step}` as Key)}</span>
        </span>}>
        <Events events={events} className="max-h-96 lg:max-h-none lg:min-h-0 lg:flex-1" />
      </Panel>
      <Panel title={t('limits')} className="self-start">
        <p>{t('lMinutes')}: {limits.minutes}</p>
        <p>{t('lTurns')}: {limits.turns}</p>
        <p>{t('lFixes')}: {limits.fixes}</p>
        <p>{t('lWorkers')}: {limits.workers}</p>
        <p>{t('lSame')}: {limits.same_call}</p>
      </Panel>
    </div>
  )
}

function Usage({ run, events }: { run: RunState; events: Ev[] }) {
  const { t, num } = useI18n()
  const tokens = stepTokens(run, events)
  const roles: Record<number, string> = { 1: 'repo', 3: 'spec', 4: 'tc', 5: 'orch', 6: 'code', 8: 'rev' }
  return (
    <Panel title={t('usage')}>
      <Grid head={[t('step'), t('model'), t('effort'), t('tokensCol'), t('seconds')]}
        rows={[...run.steps.map((s) => [t(`step${s.n}` as Key), run.config[roles[s.n]]?.model ?? '', run.config[roles[s.n]]?.effort ?? '',
          num(tokens[s.n] ?? s.tokens), s.seconds]), [<b>{t('total')}</b>, '', '', <b>{num(run.tokens)}</b>, '']]} />
    </Panel>
  )
}

function Finished({ run, events, onFresh }: Props & { run: RunState }) {
  const { t } = useI18n()
  const applied = run.steps.find((s) => s.n === 9)?.output?.applied
  const cases: any[] = run.steps.find((s) => s.n === 4)?.output?.cases ?? []
  const results: any = run.steps.find((s) => s.n === 7)?.output?.results ?? {}
  return (
    <div className="space-y-3.5" data-testid="finished">
      <Panel title={t('files')}>
        <Muted>{t(applied ? 'applied' : 'notApplied')}</Muted>
        <div className="flex flex-wrap items-center justify-between gap-3"><Downloads run={run} /><Button onClick={onFresh}>{t('fresh')}</Button></div>
        <Grid head={[t('id'), t('scenario'), t('before'), t('after')]}
          rows={cases.map((c) => [c.id, c.scenario, <Verdict passed={results[c.id]?.before?.passed} />, <Verdict passed={results[c.id]?.after?.passed} />])} />
      </Panel>
      <Evidence run={run} />
      <ReviewNotes run={run} />
      <Usage run={run} events={events} />
    </div>
  )
}

function Stopped({ meta, run, events, onFresh, onError, onStarted }: Props & { run: RunState }) {
  const { t, num, sv } = useI18n()
  const [config, setConfig] = useState<Config>(run.config)
  const [maxTokens, setMaxTokens] = useState(run.max_tokens)
  const next = Math.min(run.next_step, meta.steps.length - 1)
  const role = ({ 1: 'repo', 3: 'spec', 4: 'tc', 5: 'orch', 6: 'code', 8: 'rev' } as Record<number, string>)[next]
  const tokens = stepTokens(run, events)
  const resume = () => api(`/runs/${run.run_id}/resume`, { max_tokens: maxTokens, config })
    .then(() => onStarted(run.run_id)).catch((e: Error) => onError(e.message))
  return (
    <div className="grid grid-cols-1 items-start gap-3.5 lg:grid-cols-[360px_1fr]" data-testid="stopped">
      <Panel title={t('resumeTitle', t(`step${next}` as Key))}>
        <p data-testid="reason" className="font-semibold text-bad">{run.reason.startsWith('rejected') ? t('rejected') : sv(run.reason)}</p>
        <Grid head={[t('step'), t('status'), t('tokensCol')]} rows={meta.steps.slice(1).map((_, i) => {
          const n = i + 1
          return [t(`step${n}` as Key),
            <span className={cn(n < next ? 'text-ok' : n === next ? 'font-semibold text-you' : 'text-muted-foreground')}>{t(n < next ? 'kept' : n === next ? 'redo' : 'sNot')}</span>,
            n < next ? num(tokens[n] ?? 0) : '']
        })} />
      </Panel>
      <Panel title={t('caps')}>
        <ConfigTable meta={meta} config={config} onChange={setConfig} roles={role ? [role] : []} maxTokens={maxTokens} onMaxTokens={setMaxTokens} />
        <Muted>{t('resetHint')}</Muted>
        <div className="flex justify-end gap-2">
          <Button variant="outline" onClick={onFresh}>{t('fresh')}</Button>
          <Button data-testid="resume" onClick={resume}>{t('resume')}</Button>
        </div>
        <details><summary className="font-medium">{t('trace', events.length)}</summary><Events events={events} className="mt-2 max-h-72" /></details>
      </Panel>
    </div>
  )
}
