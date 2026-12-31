import { Moon, Sun } from 'lucide-react'
import { useCallback, useEffect, useState, useSyncExternalStore } from 'react'
import { api, type Config, type Meta, type RunRow } from '@/api'
import { Burst } from '@/components/burst'
import { Button } from '@/components/ui/button'
import { pendingAsk } from '@/derive'
import { useI18n, type Key, type Lang } from '@/i18n'
import { cn } from '@/lib/utils'
import { useRun } from '@/use-run'
import { Agents } from '@/views/Agents'
import { Pipeline } from '@/views/Pipeline'
import { PipelineDemo } from '@/views/PipelineDemo'
import { RunView } from '@/views/RunView'
import { ArchTab, CfgTab, HistTab, McpTab, OrchTab, RagTab, RepoTab, SkillTab, SubTab, TraceTab } from '@/views/Tabs'

const TABS = ['run', 'cfg', 'repo', 'sub', 'orch', 'mcp', 'rag', 'skill', 'trace', 'hist', 'arch'] as const
type Tab = (typeof TABS)[number]

// the tab lives in the URL (#/trace), so reload, the back button and saved links all land in the right place
const tabFromUrl = (): Tab => TABS.find((id) => location.hash === `#/${id}`) ?? 'run'
const watchUrl = (changed: () => void) => {
  addEventListener('hashchange', changed)
  return () => removeEventListener('hashchange', changed)
}
const setTab = (id: Tab) => { location.hash = `/${id}` }

const saved = <T,>(key: string, fallback: T): T => {
  try {
    return JSON.parse(localStorage.getItem(key) ?? '') as T
  } catch {
    return fallback
  }
}

// used when the static file is opened with no server: the frame of the interface still shows
const ROLES = ['repo', 'spec', 'tc', 'orch', 'code', 'rev']
const OFFLINE: Meta = {
  steps: Array(10).fill(''), roles: ROLES, models: { 'claude-sonnet-5-6': 'Sonnet 5.6' }, efforts: ['medium'],
  config: Object.fromEntries(ROLES.map((role) => [role, { model: 'claude-sonnet-5-6', effort: 'medium' }])),
  max_tokens: 200000, tools: [], skills: [],
  limits: { minutes: 30, turns: 20, same_call: 3, fixes: 2, workers: 3, depth: 1, model: 3, output: 2, tool: 2 }, repos: ['sample-auth-api', 'sample-web'], docs: [],
}

export default function App() {
  const { t, lang, setLang, sv } = useI18n()
  const [meta, setMeta] = useState<Meta | null>(null)
  const [offline, setOffline] = useState(false)
  const tab = useSyncExternalStore(watchUrl, tabFromUrl)
  // pipeline simulation page, not on the tab bar
  const demo = useSyncExternalStore(watchUrl, () => location.hash === '#/demo')
  const [theme, setTheme] = useState(() => document.documentElement.dataset.theme ?? 'light')
  useEffect(() => { document.documentElement.dataset.theme = theme }, [theme])
  const flipTheme = () => {
    const next = theme === 'dark' ? 'light' : 'dark'
    localStorage.setItem('theme', next)
    setTheme(next)
  }
  const [runId, setRunId] = useState<string | null>(() => saved<string | null>('run', null))
  const [config, setConfig] = useState<Config>({})
  const [maxTokens, setMaxTokens] = useState(0)
  const [error, setError] = useState('')
  const { run, events, refresh } = useRun(runId)

  useEffect(() => {
    api<Meta>('/meta').then(async (m) => {
      setMeta(m)
      setConfig({ ...m.config, ...saved<Config>('config', {}) })
      setMaxTokens(saved('max-tokens', m.max_tokens))
      // an unfinished run, if any, is reopened after the page loads
      const runs = await api<RunRow[]>('/runs')
      const active = runs.find((r) => r.active)
      setRunId((old) => active?.run_id ?? (runs.some((r) => r.run_id === old) ? old : null))
    }).catch(() => setOffline(true))
  }, [])
  useEffect(() => { localStorage.setItem('run', JSON.stringify(runId)) }, [runId])
  useEffect(() => {
    if (Object.keys(config).length) {
      localStorage.setItem('config', JSON.stringify(config))
      localStorage.setItem('max-tokens', JSON.stringify(maxTokens))
    }
  }, [config, maxTokens])

  const open = useCallback((id: string) => {
    setError('')
    setRunId(id)
    setTab('run')
    refresh()
  }, [refresh])
  const fresh = () => { setError(''); setRunId(null) }
  const pause = () => api(`/runs/${runId}/pause`, {}).catch((e: Error) => setError(e.message))

  if (demo) return <PipelineDemo />
  const m = meta ?? (offline ? OFFLINE : null)
  if (!m) return null
  const ask = pendingAsk(run, events)
  const say: Key = !run ? 'sayNew' : ask ? ({ answer: 'sayAnswer', approve: 'sayApprove', apply: 'sayApply' } as const)[ask.data.type]
    : run.active ? 'sayRun' : run.status === 'done' ? 'sayDone' : 'sayStopped'
  const yours = !run || !!ask || (!run.active && run.status !== 'done')
  const props = { meta: m, run, events }

  return (
    <div className="flex min-h-full flex-col lg:h-full">
      <header className="flex shrink-0 flex-wrap items-stretch justify-between border-b bg-card px-3 lg:h-11 lg:flex-nowrap lg:px-5">
        <h1 className="self-center py-2 text-[15px] font-semibold whitespace-nowrap lg:py-0">{t('title')}</h1>
        <nav className="order-last flex w-full min-w-0 overflow-x-auto lg:order-none lg:mr-auto lg:ml-3 lg:w-auto xl:ml-7" role="tablist">
          {TABS.map((id) => (
            <button key={id} type="button" role="tab" aria-selected={tab === id}
              ref={tab === id ? (el) => el?.scrollIntoView({ block: 'nearest', inline: 'nearest' }) : undefined} data-testid={`tab-${id}`} onClick={() => setTab(id)}
              className={cn('border-b-[3px] border-transparent px-2.5 py-2 whitespace-nowrap text-muted-foreground lg:px-1.5 lg:py-0 xl:px-2.5 hover:text-foreground', tab === id && 'border-primary text-primary')}>
              {t(id)}
            </button>
          ))}
        </nav>
        <div className="ml-auto flex items-center gap-2 py-1.5 lg:ml-0 lg:py-0">
          {run?.active && <Button variant="outline" size="sm" data-testid="pause" onClick={pause}>{t('pause')}</Button>}
          <Button variant="outline" size="icon-sm" data-testid="theme" onClick={flipTheme}
            aria-label={t(theme === 'dark' ? 'toLight' : 'toDark')} title={t(theme === 'dark' ? 'toLight' : 'toDark')}>
            {theme === 'dark' ? <Sun /> : <Moon />}
          </Button>
          <button type="button" role="switch" aria-checked={lang === 'en'} data-testid="lang" onClick={() => setLang(lang === 'vi' ? 'en' : 'vi')}
            aria-label={t('toOtherLang')} title={t('toOtherLang')}
            className="flex h-8 overflow-hidden rounded-lg border text-xs hover:border-primary">
            {(['vi', 'en'] as Lang[]).map((code) => (
              <span key={code} className={cn('grid w-10 place-items-center text-muted-foreground', lang === code && 'bg-primary text-primary-foreground')}>
                {code === 'vi' ? 'VIE' : 'ENG'}
              </span>
            ))}
          </button>
        </div>
      </header>
      <Pipeline {...props} />
      <Agents {...props} />
      {(offline || error) && (
        <p role="alert" className="shrink-0 border-b border-bad bg-bad-soft px-5 py-1.5 text-bad">{offline ? t('noServer') : sv(error)}</p>
      )}
      <main className="flex-1 px-3 py-3.5 lg:min-h-0 lg:overflow-auto lg:px-5">
        {tab === 'run' && <RunView key={runId ?? 'new'} {...props} config={config} maxTokens={maxTokens} onStarted={open} onFresh={fresh} onError={setError} refresh={refresh} onConfig={setConfig} />}
        {tab === 'cfg' && meta && <CfgTab meta={meta} config={config} onChange={setConfig} maxTokens={maxTokens} onMaxTokens={setMaxTokens} />}
        {tab === 'repo' && <RepoTab {...props} />}
        {tab === 'sub' && meta && <SubTab {...props} />}
        {tab === 'orch' && <OrchTab {...props} />}
        {tab === 'mcp' && <McpTab {...props} />}
        {tab === 'rag' && <RagTab {...props} />}
        {tab === 'skill' && <SkillTab {...props} />}
        {tab === 'trace' && <TraceTab {...props} />}
        {tab === 'hist' && <HistTab meta={m} current={runId} onOpen={open} onError={setError} />}
        {tab === 'arch' && <ArchTab {...props} />}
      </main>
      <footer className="sticky bottom-0 flex min-h-12 shrink-0 items-center gap-3 border-t bg-card px-3 py-1.5 lg:static lg:h-12 lg:px-5 lg:py-0">
        <div className={cn('flex shrink-0 items-center justify-center gap-1.5 rounded-md px-2.5 py-1 font-semibold whitespace-nowrap lg:min-w-32',
          yours ? 'bg-you-soft text-you' : run?.active ? 'bg-run-soft text-run-text' : 'bg-accent text-primary')}>
          {run?.active && !yours && <Burst working className="text-spark" />}
          {t(yours ? 'whoYou' : 'who')}
        </div>
        <div className="min-w-0 text-[13px] leading-snug lg:text-base">{t(say)}</div>
      </footer>
    </div>
  )
}
