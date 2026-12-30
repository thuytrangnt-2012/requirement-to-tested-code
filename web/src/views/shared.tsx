import type { ReactNode } from 'react'
import type { Choice, Config, Meta } from '@/api'
import { Card } from '@/components/ui/card'
import { Input } from '@/components/ui/input'
import { NativeSelect, NativeSelectOption } from '@/components/ui/native-select'
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from '@/components/ui/table'
import { useI18n, type Key } from '@/i18n'
import { cn } from '@/lib/utils'

export function Panel({ title, children, className }: { title?: ReactNode; children: ReactNode; className?: string }) {
  return (
    <Card className={cn('min-w-0 gap-3 px-4 py-4 shadow-none', className)}>
      {title && <h2 className="text-[15px] font-semibold">{title}</h2>}
      {children}
    </Card>
  )
}

export function Grid({ head, rows, className }: { head: ReactNode[]; rows: ReactNode[][]; className?: string }) {
  // a wide table on a narrow screen scrolls inside its box instead of squeezing columns to one word
  return (
    <Table className={cn('text-[13.5px] tabular-nums', head.length > 3 && 'min-w-[620px] lg:min-w-0', className)}>
      <TableHeader>
        <TableRow>{head.map((h, i) => <TableHead key={i} className="h-8 text-muted-foreground">{h}</TableHead>)}</TableRow>
      </TableHeader>
      <TableBody>
        {rows.map((row, i) => (
          <TableRow key={i}>{row.map((cell, j) => <TableCell key={j} className="py-1.5 align-top whitespace-normal">{cell}</TableCell>)}</TableRow>
        ))}
      </TableBody>
    </Table>
  )
}

export const Muted = ({ children, className }: { children: ReactNode; className?: string }) => (
  <p className={cn('text-muted-foreground', className)}>{children}</p>
)

export const Cite = ({ children, tone }: { children: ReactNode; tone?: 'you' }) => (
  <span className={cn('ml-1.5 rounded-md bg-muted px-1.5 py-0.5 font-mono text-xs', tone === 'you' ? 'text-you' : 'text-muted-foreground')}>{children}</span>
)

export const Verdict = ({ passed }: { passed: boolean | undefined }) => {
  const { t } = useI18n()
  if (passed === undefined) return <span className="text-muted-foreground">{t('notTried')}</span>
  return <span className={cn('font-semibold', passed ? 'text-ok' : 'text-bad')}>{t(passed ? 'pass' : 'fail')}</span>
}

export const ROLE_KEYS: Record<string, [Key, Key]> = {
  repo: ['rRepo', 'dRepo'], spec: ['rSpec', 'dSpec'], tc: ['rTc', 'dTc'], orch: ['rOrch', 'dOrch'],
  code: ['rCode', 'dCode'], rev: ['rRev', 'dRev'],
}

/** Model, effort and token limit of each step. */
export function ConfigTable({ meta, config, onChange, roles, maxTokens, onMaxTokens }: {
  meta: Meta; config: Config; onChange: (c: Config) => void; roles?: string[]
  maxTokens: number; onMaxTokens: (n: number) => void
}) {
  const { t, num } = useI18n()
  const set = (role: string, change: Partial<Choice>) => onChange({ ...config, [role]: { ...config[role], ...change } })
  const rows = (roles ?? meta.roles).map((role) => {
    const choice = config[role]
    const custom = !(choice.model in meta.models)
    const [name, kind] = ROLE_KEYS[role]
    return [
      t(name), <span className="text-muted-foreground">{t(kind)}</span>,
      <div className="flex flex-wrap gap-2">
        <NativeSelect data-testid={`model-${role}`} aria-label={`${t('model')} ${t(name)}`} value={custom ? 'custom' : choice.model}
          onChange={(e) => set(role, { model: e.target.value === 'custom' ? '' : e.target.value })}>
          {Object.entries(meta.models).map(([id, label]) => <NativeSelectOption key={id} value={id}>{label}</NativeSelectOption>)}
          <NativeSelectOption value="custom">{t('customModel')}</NativeSelectOption>
        </NativeSelect>
        {custom && <Input className="w-48" aria-label={t('modelId', t(name))} placeholder="claude-sonnet-5-6" value={choice.model}
          onChange={(e) => set(role, { model: e.target.value.trim() })} />}
      </div>,
      <NativeSelect data-testid={`effort-${role}`} aria-label={`Effort ${t(name)}`} value={choice.effort} onChange={(e) => set(role, { effort: e.target.value })}>
        {meta.efforts.map((e) => <NativeSelectOption key={e} value={e}>{e}</NativeSelectOption>)}
      </NativeSelect>,
      <Input className="w-28 text-right" type="number" min={500} step={500} data-testid={`limit-${role}`} aria-label={`${t('capStep')} ${t(name)}`}
        placeholder={t('noCap')} value={choice.limit ?? ''} onChange={(e) => set(role, { limit: e.target.value ? Number(e.target.value) : null })} />,
    ]
  })
  return (
    <>
      <Grid head={[t('step'), t('kind'), t('modelYou'), t('effort'), t('capStep')]} rows={rows} />
      <label className="flex flex-wrap items-center justify-end gap-3 font-medium">
        {t('wholeRun')}
        <Input className="w-32 text-right" type="number" min={500} step={1000} data-testid="max-tokens" value={maxTokens || ''}
          onChange={(e) => onMaxTokens(Number(e.target.value))} />
        <span className="w-24 text-muted-foreground">{t('tokens', num(maxTokens))}</span>
      </label>
      <Muted>{t('capHint')}</Muted>
    </>
  )
}
