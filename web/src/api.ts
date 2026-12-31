export type Choice = { model: string; effort: string; limit?: number | null }
export type Config = Record<string, Choice>

export type Meta = {
  steps: string[]; roles: string[]; models: Record<string, string>; efforts: string[]; config: Config; max_tokens: number
  tools: { server: string; tools: string[]; permission: 'allow' | 'ask' | 'deny'; scope: string }[]
  skills: { name: string; description: string; description_vi: string }[]
  limits: { minutes: number; turns: number; same_call: number; fixes: number; workers: number; depth: number; model: number; output: number; tool: number }
  repos: string[]; docs: string[]
}

export type StepEntry = { n: number; status: string; tokens: number; seconds: number; output?: any }

export type RunState = {
  run_id: string; request: string; status: string; reason: string; next_step: number; tokens: number; max_tokens: number
  config: Config; steps: StepEntry[]; active: boolean; pending: number | null; overview: string; files: string[]
}

export type RunRow = Pick<RunState, 'run_id' | 'request' | 'status' | 'reason' | 'next_step' | 'tokens' | 'max_tokens' | 'active'> & { updated: number }

export type Ev = { seq: number; at: string; step: number | null; actor: string; kind: string; [key: string]: any }

export async function api<R>(path: string, body?: unknown): Promise<R> {
  const response = await fetch(`/api${path}`, body === undefined ? undefined : {
    method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body),
  })
  if (!response.ok) {
    const detail = await response.json().then((b) => b.detail).catch(() => '')
    throw new Error(typeof detail === 'string' && detail ? detail : `HTTP ${response.status}`)
  }
  return response.json()
}

export const fileUrl = (run: string, name: string) => `/api/runs/${run}/files/${name}`
