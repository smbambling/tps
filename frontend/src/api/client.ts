import type { ChangePreview } from './types'

export const STALE_MESSAGE = 'This record changed. Reload it.'

export class ApiError extends Error {
  readonly status: number
  readonly detail: unknown

  constructor(status: number, detail: unknown) {
    super(typeof detail === 'string' ? detail : messageOf(detail) ?? `Request failed (${status})`)
    this.status = status
    this.detail = detail
  }
}

/** 409: the base revision is stale (D-4). Never retried or overwritten silently. */
export class ConflictError extends ApiError {}

/** 422 with a preview: the change has blocking impacts and nothing was saved. */
export class BlockedError extends ApiError {
  readonly preview: ChangePreview

  constructor(status: number, detail: { preview: ChangePreview }) {
    super(status, detail)
    this.preview = detail.preview
  }
}

function messageOf(detail: unknown): string | undefined {
  if (detail && typeof detail === 'object' && 'message' in detail) {
    return String((detail as { message: unknown }).message)
  }
  return undefined
}

type Query = Record<string, string | number | null | undefined>

export function withQuery(path: string, query?: Query): string {
  if (!query) return path
  const params = new URLSearchParams()
  for (const [k, v] of Object.entries(query)) {
    if (v !== undefined && v !== null && v !== '') params.set(k, String(v))
  }
  const qs = params.toString()
  return qs ? `${path}?${qs}` : path
}

export async function api<T>(
  path: string,
  init?: { method?: string; body?: unknown; query?: Query },
): Promise<T> {
  const resp = await fetch(`/api/v1${withQuery(path, init?.query)}`, {
    method: init?.method ?? 'GET',
    headers: init?.body !== undefined ? { 'Content-Type': 'application/json' } : undefined,
    body: init?.body !== undefined ? JSON.stringify(init.body) : undefined,
  })
  if (resp.ok) return (await resp.json()) as T

  let detail: unknown = null
  try {
    detail = ((await resp.json()) as { detail?: unknown }).detail ?? null
  } catch {
    detail = resp.statusText
  }
  if (resp.status === 409) throw new ConflictError(409, detail ?? STALE_MESSAGE)
  if (
    resp.status === 422 &&
    detail &&
    typeof detail === 'object' &&
    'preview' in detail
  ) {
    throw new BlockedError(422, detail as { preview: ChangePreview })
  }
  throw new ApiError(resp.status, detail)
}
