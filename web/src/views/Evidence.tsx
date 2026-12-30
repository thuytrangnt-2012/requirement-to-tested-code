import { useState } from 'react'
import { fileUrl, type RunState } from '@/api'
import { Button } from '@/components/ui/button'
import { Dialog, DialogContent, DialogFooter, DialogHeader, DialogTitle } from '@/components/ui/dialog'
import { useI18n } from '@/i18n'
import { cn } from '@/lib/utils'
import { Muted, Panel, Verdict } from '@/views/shared'

export function Evidence({ run }: { run: RunState }) {
  const { t } = useI18n()
  const [picked, setPicked] = useState<string | null>(null)
  const results: Record<string, any> = run.steps.find((s) => s.n === 7)?.output?.results ?? {}
  const cases: any[] = run.steps.find((s) => s.n === 4)?.output?.cases ?? []
  const scenario = (id: string) => cases.find((c) => c.id === id)?.scenario ?? ''
  const image = (id: string, version: string) => fileUrl(run.run_id, `evidence/${id}-${version}.png`)
  const chosen = picked ? results[picked] : null
  return (
    <Panel title={t('evidence')}>
      <Muted>{t('compare')}</Muted>
      <div className="grid grid-cols-[repeat(auto-fill,minmax(210px,1fr))] gap-2.5">
        {Object.entries(results).map(([id, r]) => (
          <button key={id} type="button" data-testid={`shot-${id}`} onClick={() => setPicked(id)}
            className="overflow-hidden rounded-lg border bg-card text-left focus-visible:outline-3 focus-visible:outline-ring">
            <img src={image(id, 'after')} alt={`${id} ${t('after')}`} className="aspect-[4/3] w-full object-contain" />
            <div className="border-t px-2.5 py-1.5 text-[12.5px]">
              <b>{id}</b> <Verdict passed={r.after?.passed} /> · {scenario(id)}
            </div>
          </button>
        ))}
      </div>
      <Dialog open={!!chosen} onOpenChange={(open) => !open && setPicked(null)}>
        <DialogContent className="max-h-[90vh] overflow-auto sm:max-w-[920px]">
          <DialogHeader><DialogTitle className="text-[15px]">{picked}: {picked && scenario(picked)}</DialogTitle></DialogHeader>
          {chosen && picked && (
            <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
              {(['before', 'after'] as const).map((version) => (
                <figure key={version}>
                  <figcaption className={cn('mb-1 font-semibold', chosen[version]?.passed ? 'text-ok' : 'text-bad')}>
                    {t(version)}: {t(chosen[version]?.passed ? 'pass' : 'fail')}
                  </figcaption>
                  <img src={image(picked, version)} alt={`${picked} ${t(version)}`} className="w-full rounded-lg border" />
                </figure>
              ))}
            </div>
          )}
          <DialogFooter className="items-center sm:justify-between">
            <Muted>{chosen && !chosen.before?.passed && chosen.after?.passed ? t('caught') : ''}</Muted>
            <Button onClick={() => setPicked(null)}>{t('close')}</Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </Panel>
  )
}
