import { useEffect, useState } from 'react'
import { api, type Config, type Ev, type Meta, type RunRow, type RunState } from '@/api'
import { Button } from '@/components/ui/button'
import { stepTokens } from '@/derive'
import { useI18n, type Key } from '@/i18n'
import { cn } from '@/lib/utils'
import { agentList } from '@/views/Agents'
import { Events } from '@/views/RunView'
import { Cite, ConfigTable, Grid, Muted, Panel } from '@/views/shared'

type Props = { meta: Meta; run: RunState | null; events: Ev[] }

const output = (run: RunState | null, n: number) => run?.steps.find((s) => s.n === n)?.output
const ROLE_OF_STEP: Record<number, string> = { 1: 'repo', 3: 'spec', 4: 'tc', 5: 'orch', 6: 'code', 8: 'rev' }

export function CfgTab(p: { meta: Meta; config: Config; onChange: (c: Config) => void; maxTokens: number; onMaxTokens: (n: number) => void }) {
  const { t } = useI18n()
  return (
    <Panel title={t('caps')} className="mx-auto w-full max-w-5xl">
      <ConfigTable {...p} />
      <Muted>{t('cfgHint')}</Muted>
    </Panel>
  )
}

export function RepoTab({ meta, run, events }: Props) {
  const { t } = useI18n()
  return (
    <div className="grid grid-cols-1 items-start gap-3.5 lg:grid-cols-[380px_1fr]">
      <Panel title={t('repos')}>
        {meta.repos.map((repo) => (
          <div key={repo} className="rounded-lg border px-3 py-2">
            <b className="block">{repo}</b>
            <span className="text-muted-foreground">{t('readOnly')}</span>
            <div className="mt-1 font-mono text-xs leading-relaxed text-muted-foreground">
              {events.filter((e) => e.actor === `repo:${repo}` && e.kind === 'tool').map((e) => <div key={e.seq}>{e.name.replace('repo.', '')} {e.target}</div>)}
            </div>
          </div>
        ))}
      </Panel>
      <Panel title={t('overview')}>
        {run?.overview ? <Markdown text={run.overview} /> : <Muted>{t('notAnalyzed')}</Muted>}
      </Panel>
    </div>
  )
}

/** overview.md holds only headings and bullet points. */
function Markdown({ text }: { text: string }) {
  const { sv } = useI18n()
  return (
    <div className="space-y-1">
      {text.split('\n').map((line, i) => line.startsWith('## ') ? <h3 key={i} className="pt-2 font-semibold">{line.slice(3)}</h3>
        : line.startsWith('- ') ? <p key={i} className="pl-4 -indent-3">• {sv(line.slice(2))}</p> : null)}
    </div>
  )
}

export function SubTab({ meta, run, events }: Props) {
  const { t, num } = useI18n()
  const info: Record<string, [Key, Key, Key]> = {
    repo: ['subRepoIn', 'subRepoTools', 'subRepoOut'], spec: ['subSpecIn', 'subSpecTools', 'subSpecOut'],
    tc: ['subTcIn', 'subTcTools', 'subTcOut'], orch: ['subOrchIn', 'subOrchTools', 'subOrchOut'], code: ['subCodeIn', 'subCodeTools', 'subCodeOut'], rev: ['subRevIn', 'subRevTools', 'subRevOut'],
  }
  const seconds = run?.steps.filter((s) => s.n > 0) ?? []
  const all = seconds.reduce((a, s) => a + s.seconds, 0) || 1
  let at = 0
  return (
    <Panel>
      <Grid head={[t('agent'), t('model'), t('tokensCol'), t('receives'), t('toolsPerm'), t('returns')]}
        rows={agentList(meta, run).map((a) => {
          const choice = run?.config[a.role] ?? meta.config[a.role]
          const used = events.filter((e) => e.actor === a.actor && e.kind === 'model').reduce((x, e) => x + e.tokens, 0)
          return [<b>{t(a.name, a.arg)}</b>, meta.models[choice.model] ?? choice.model, num(used), ...info[a.role].map((k) => t(k))]
        })} />
      <h2 className="text-[15px] font-semibold">{t('order')}</h2>
      <div className="space-y-1">
        {seconds.map((s) => {
          const left = (at / all) * 100
          at += s.seconds
          return (
            <div key={s.n} className="grid grid-cols-[96px_minmax(0,1fr)_44px] items-center gap-2 text-[12.5px] lg:grid-cols-[150px_1fr_56px]">
              <span>{t(`step${s.n}` as Key)}</span>
              <div className="relative h-4 rounded-[5px] bg-muted">
                <i className={cn('absolute top-0 h-full rounded-[5px]', ROLE_OF_STEP[s.n] ? 'bg-primary' : 'bg-muted-foreground')}
                  style={{ left: `${left}%`, width: `${Math.max(0.6, (s.seconds / all) * 100)}%` }} />
              </div>
              <span className="text-right text-muted-foreground tabular-nums">{s.seconds}s</span>
            </div>
          )
        })}
      </div>
    </Panel>
  )
}

export function OrchTab({ meta, run, events }: Props) {
  const { t, sv } = useI18n()
  const tasks: any[] = output(run, 5)?.tasks ?? []
  const done: any[] = output(run, 6)?.workers ?? []
  const complexity = output(run, 2)?.complexity
  const refused = events.filter((e) => e.kind === 'rejected_output' && e.actor === 'orch')
  const back = events.filter((e) => e.actor === 'orch' && e.kind === 'note' && e.what.includes('self-fix'))
  return (
    <Panel title={t('orchTitle')}>
      {complexity && <p>{t('complexity')}: <b>{t(`level_${complexity.level}` as Key)}</b> ({complexity.score}/{complexity.max})</p>}
      {tasks.length
        ? <Grid head={[t('worker'), t('goal'), t('writes'), t('runsCol')]} rows={tasks.map((task) => {
            const id = task.id ?? task.worker
            const runs = done.find((w) => w.id === id)?.runs ?? events.filter((e) => e.kind === 'worker' && e.actor === id && e.status === 'start').length
            return [<b>{id}</b>, task.goal, <span className="font-mono text-xs">{task.write.join(', ')}</span>, runs || '']
          })} />
        : <Muted>{t('noPlan')}</Muted>}
      {refused.map((e) => <p key={e.seq} className="text-bad">{t('refused')}: {e.errors.map(sv).join('; ')}</p>)}
      {back.map((e) => <p key={e.seq} className="font-semibold text-you">{sv(e.what)}</p>)}
      <h2 className="text-[15px] font-semibold">{t('limits')}</h2>
      <Grid head={[t('limit'), t('value')]} rows={[[t('lWorkers'), meta.limits.workers], [t('lDepth'), meta.limits.depth],
        [t('lFixes'), meta.limits.fixes], [t('lSameFile'), t('lRefuse')], [t('lMinutes'), meta.limits.minutes], [t('lTurns'), meta.limits.turns], [t('lSame'), meta.limits.same_call],
        [t('lModel'), meta.limits.model]]} />
    </Panel>
  )
}

export function McpTab({ meta, events }: Props) {
  const { t } = useI18n()
  const scope: Record<string, Key> = { read: 'sRead', write: 'sWrite', delete: 'sDelete', apply: 'sApply', test: 'sTest', shot: 'sShot' }
  const calls = events.filter((e) => e.kind === 'tool' && e.name !== 'docs.search')
  return (
    <Panel title={t('mcpTitle')}>
      <Grid head={[t('server'), t('tool'), t('permission'), t('scope'), t('calls')]} rows={meta.tools.map((row) => [
        row.server, row.tools.map((name) => name.split('.')[1]).join(', '),
        <span data-testid={`perm-${row.tools[0]}`} className={cn('rounded-[5px] px-2 text-xs font-semibold',
          row.permission === 'allow' ? 'bg-ok-soft text-ok' : row.permission === 'ask' ? 'bg-you-soft text-you' : 'bg-bad-soft text-bad')}>{row.permission}</span>,
        t(scope[row.scope]), calls.filter((e) => row.tools.includes(e.name) && e.decision === 'allow').length])} />
      <h2 className="text-[15px] font-semibold">{t('recent')}</h2>
      <Events events={calls.slice(-12)} />
    </Panel>
  )
}

export function RagTab({ meta, run, events }: Props) {
  const { t } = useI18n()
  const queries = events.filter((e) => e.kind === 'rag')
  const quoted: any[] = (output(run, 3)?.requirements ?? []).filter((r: any) => r.quote)
  return (
    <Panel title={t('docStore')}>
      <p>{[...meta.docs, 'overview.md'].join(', ')}. {t('ragHow')}</p>
      <h2 className="text-[15px] font-semibold">{t('queries')}</h2>
      {queries.length
        ? <Grid head={[t('query'), t('result')]} rows={queries.map((q) => [q.query, q.found.length ? q.found.map((f: string) => <Cite key={f}>{f}</Cite>) : <span className="font-semibold text-you">{t('notFound')}</span>])} />
        : <Muted>{t('noQueries')}</Muted>}
      {quoted.length > 0 && <h2 className="text-[15px] font-semibold">{t('cited')}</h2>}
      {quoted.map((r) => (
        <div key={r.id}>
          <p><b>{r.id}</b><Cite>{r.file}:{r.line}</Cite></p>
          <pre className="mt-1 rounded-lg border bg-code px-3 py-2 font-mono text-xs whitespace-pre-wrap">{r.quote}</pre>
        </div>
      ))}
    </Panel>
  )
}

export function SkillTab({ meta, events }: Props) {
  const { t, lang } = useI18n()
  const steps: Record<string, number> = { 'analyze-repo': 1, 'write-spec': 3, 'write-test-cases': 4 }
  const loaded = new Set(events.filter((e) => e.kind === 'skill').map((e) => e.skill))
  return (
    <Panel title={t('skills')}>
      <Grid head={['Skill', t('desc'), t('step'), t('status')]} rows={meta.skills.map((s) => [
        s.name, lang === 'en' ? s.description : s.description_vi, t(`step${steps[s.name]}` as Key),
        <span className={loaded.has(s.name) ? 'font-semibold text-ok' : 'text-muted-foreground'}>{t(loaded.has(s.name) ? 'loaded' : 'notLoaded')}</span>])} />
      <Muted>{t('skillHint')}</Muted>
    </Panel>
  )
}

export function TraceTab({ events }: Props) {
  const { t } = useI18n()
  return (
    <Panel title={t('traceTitle', events.length)} className="h-full min-h-0">
      <Events events={events} className="min-h-0 flex-1" />
    </Panel>
  )
}

export function HistTab({ meta, current, onOpen, onError }: { meta: Meta; current: string | null; onOpen: (id: string) => void; onError: (m: string) => void }) {
  const { t, num, lang } = useI18n()
  const [runs, setRuns] = useState<RunRow[] | null>(null)
  const [picked, setPicked] = useState<string | null>(current)
  const [detail, setDetail] = useState<RunState | null>(null)
  useEffect(() => { api<RunRow[]>('/runs').then(setRuns).catch((e: Error) => onError(e.message)) }, [current])
  const id = picked ?? runs?.[0]?.run_id ?? null
  useEffect(() => { if (id) api<RunState>(`/runs/${id}`).then(setDetail).catch(() => {}) }, [id])

  if (!runs?.length) return <Panel title={t('hist')}><Muted>{t('noRuns')}</Muted></Panel>
  const state = (r: RunRow) => r.active ? t('running') : r.status === 'done' ? t('stDone')
    : `${t(r.status === 'running' ? 'stInterrupted' : 'stStopped')}: ${t(`step${Math.min(r.next_step, 9)}` as Key)}`
  const resume = (from: number | null) => api(`/runs/${id}/resume`, from === null ? {} : { from_step: from })
    .then(() => onOpen(id!)).catch((e: Error) => onError(e.message))
  return (
    <div className="grid grid-cols-1 items-start gap-3.5 lg:grid-cols-[320px_1fr]">
      <Panel title={t('runs')}>
        <div className="max-h-[60vh] space-y-1.5 overflow-auto">
          {runs.map((r) => (
            <button key={r.run_id} type="button" data-testid="run-row" aria-pressed={r.run_id === id} onClick={() => setPicked(r.run_id)}
              className={cn('block w-full rounded-lg border px-2.5 py-1.5 text-left text-[13px]', r.run_id === id && 'border-primary bg-accent')}>
              <b>{r.run_id}</b> <span className="text-muted-foreground">{new Date(r.updated * 1000).toLocaleString(lang === 'vi' ? 'vi-VN' : 'en-GB', { hour: '2-digit', minute: '2-digit', day: '2-digit', month: '2-digit' })}</span>
              <br />{state(r)} · {t('tokens', num(r.tokens))}
            </button>
          ))}
        </div>
      </Panel>
      {detail && detail.run_id === id && (
        <Panel title={detail.run_id}>
          <p className="text-muted-foreground">{detail.request}</p>
          <Grid head={[t('step'), t('status'), `${t('model')} · ${t('effort')}`, t('tokensCol'), '']} rows={meta.steps.slice(1).map((_, i) => {
            const n = i + 1
            const entry = detail.steps.find((s) => s.n === n)
            const choice = detail.config[ROLE_OF_STEP[n]]
            return [t(`step${n}` as Key),
              <span className={n < detail.next_step ? 'font-semibold text-ok' : 'text-muted-foreground'}>{t(n < detail.next_step ? 'sFinished' : entry ? 'sStoppedHere' : 'sNot')}</span>,
              choice && entry ? `${meta.models[choice.model] ?? choice.model} · ${choice.effort}` : '',
              entry ? num(entry.tokens) : '',
              !detail.active && n <= Math.min(detail.next_step, 9) && entry ? <Button variant="link" size="xs" data-testid={`from-${n}`} onClick={() => resume(n)}>{t('from')}</Button> : '']
          })} />
          <div className="flex justify-end gap-2">
            <Button variant="outline" data-testid="open-run" onClick={() => onOpen(detail.run_id)}>{t('open')}</Button>
            {!detail.active && detail.status !== 'done' && <Button onClick={() => resume(null)}>{t('resume')}</Button>}
          </div>
        </Panel>
      )}
    </div>
  )
}

export function ArchTab({ meta, run, events }: Props) {
  const { t, num } = useI18n()
  const tokens = stepTokens(run, events)
  const boxes: [Key, Key, 'agent' | 'human' | ''][] = [['nRepo', 'kSub', 'agent'], ['nSpec', 'kModel', ''], ['nTc', 'kModel', ''], ['nOk', 'kHuman', 'human'],
    ['nOrch', 'kOrch', 'agent'], ['nCode', 'kWorker', 'agent'], ['nPw', 'kCode', ''], ['nRev', 'kSub', 'agent'], ['nOut', 'kHuman', 'human']]
  const at = [1, 3, 4, 4, 5, 6, 7, 8, 9]
  return (
    <div className="space-y-2.5">
      <div className="rounded-xl border-2 border-foreground bg-card px-3 py-2">
        <b>Harness</b> <span className="text-muted-foreground">{t('archHarness')}</span>
        <div className="mt-1.5 rounded-lg border-2 border-dashed border-primary px-2.5 py-2">
          <b>Workflow</b> <span className="text-muted-foreground">{t('archFlow')}</span>
          <div className="mt-1.5 grid grid-cols-2 gap-1.5 sm:grid-cols-5 lg:flex">
            {boxes.map(([name, kind, tone], i) => (
              <div key={name} className={cn('flex-1 rounded-lg border p-1.5 text-center text-[12.5px]', tone === 'agent' && 'border-primary bg-accent', tone === 'human' && 'border-you-soft bg-you-soft')}>
                {t(name)}
                <small className="block text-[11.5px] text-muted-foreground">{t(kind, '')}{tokens[at[i]] ? ` · ${num(tokens[at[i]])}` : ''}</small>
              </div>
            ))}
          </div>
        </div>
        <div className="mt-2 grid grid-cols-1 gap-2 text-[12.5px] sm:grid-cols-3">
          <div className="rounded-lg border px-2.5 py-1.5"><b>Skill</b>: {meta.skills.map((s) => s.name).join(', ')}</div>
          <div className="rounded-lg border px-2.5 py-1.5"><b>MCP</b>: repo, playwright</div>
          <div className="rounded-lg border px-2.5 py-1.5"><b>RAG</b>: BM25, {meta.docs.length} + overview.md</div>
        </div>
      </div>
      <Panel>
        <Grid head={[t('concept'), t('here')]} rows={[['Workflow', t('cWorkflow')], ['Agent, subagent', t('cAgent')], ['Orchestrator', t('cOrch')]]} />
      </Panel>
    </div>
  )
}
