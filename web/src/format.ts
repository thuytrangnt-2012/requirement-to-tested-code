import type { Ev } from '@/api'
import type { Key, T } from '@/i18n'

/** One event as one readable line in the selected language. Text written by the model is left as it is. */
export function eventLine(e: Ev, t: T, sv: (value: string) => string): { actor: string; text: string; bad: boolean } {
  const step = (n: number) => t(`step${n}` as Key)
  const actor = sv(e.actor)
  const say = (text: string, bad = false) => ({ actor, text, bad })
  switch (e.kind) {
    case 'run_start': return say(t('eRun', sv(e.what.split(': ').slice(1).join(': '))))
    case 'step_start': return say(t('eStep', step(e.step!)))
    case 'step_end': return say(t('eStepEnd', t('tokens', e.tokens)), e.status !== 'done')
    case 'model': return e.error ? say(t('eModelErr', sv(e.error)), true) : say(`${t('eModel', e.tokens)} (${e.model}, ${e.effort})`)
    case 'tool': {
      const call = `${e.name} ${sv(e.target ?? '')}`.trim()
      if (e.decision === 'deny') return say(`${t('eBlocked', call)}: ${sv(e.reason)}`, true)
      return e.ok ? say(call) : say(`${call}: ${t('eToolErr', sv(e.error))}`, true)
    }
    case 'rejected_output': return say(t('eReject', e.errors.map(sv).join('; ')), true)
    case 'retry': return say(sv(e.what), true)
    case 'rag': return say(`${t('eRag', e.query)}: ${e.found.join(', ') || t('notFound')}`)
    case 'skill': return say(t('eSkill', e.skill))
    case 'ask': return say(t('eAsk', e.question))
    case 'human': return say(t('eHuman', e.answer))
    case 'test': {
      if (e.version) {
        const passed = e.results.filter((r: any) => r.passed).length
        return say(`${t(e.version === 'before' ? 'before' : 'after')}, ${t('eBrowser', `${passed}/${e.results.length}`)}`, passed < e.results.length)
      }
      return say(t('ePytest', `${e.passed.length}/${e.passed.length + e.failed.length}`), e.exit_code !== 0)
    }
    case 'run_end': return say(t('eRunEnd', `${e.status} ${sv(e.reason ?? '')}`.trim()), e.status !== 'done')
    default: return say(sv(e.what ?? e.kind), false)
  }
}
