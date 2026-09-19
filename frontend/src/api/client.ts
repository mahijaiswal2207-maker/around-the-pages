import { loadSession } from '../session'

const BASE_URL = (import.meta.env.VITE_API_URL ?? 'http://localhost:8000').replace(/\/$/, '')

export class ApiError extends Error {
  status: number
  constructor(status: number, message: string) {
    super(message)
    this.name = 'ApiError'
    this.status = status
  }
}

// The session provider registers a callback here so that a stale identity (e.g. the
// database was reset, or the user id was never valid) sends the user back to the
// join screen instead of leaving every page showing an error.
let onSessionInvalid: (() => void) | null = null
export function setSessionInvalidHandler(handler: (() => void) | null) {
  onSessionInvalid = handler
}

/** FastAPI errors are `{detail: "message"}` or, for validation, `{detail: [{msg, loc}]}`. */
function errorMessage(body: unknown, fallback: string): string {
  const detail = (body as { detail?: unknown } | null)?.detail
  if (typeof detail === 'string') return detail
  if (Array.isArray(detail)) {
    const msgs = detail.map((d) => (d as { msg?: string }).msg).filter(Boolean)
    if (msgs.length) return msgs.join('; ')
  }
  return fallback
}

interface RequestOptions {
  method?: 'GET' | 'POST' | 'PUT' | 'PATCH' | 'DELETE'
  body?: unknown
  query?: Record<string, string | number | undefined>
}

export async function api<T>(path: string, { method = 'GET', body, query }: RequestOptions = {}): Promise<T> {
  const url = new URL(BASE_URL + path)
  for (const [k, v] of Object.entries(query ?? {})) {
    if (v !== undefined) url.searchParams.set(k, String(v))
  }

  const headers: Record<string, string> = {}
  if (body !== undefined) headers['Content-Type'] = 'application/json'
  const session = loadSession()
  if (session) headers['X-User-Id'] = String(session.userId)

  let response: Response
  try {
    response = await fetch(url, {
      method,
      headers,
      body: body === undefined ? undefined : JSON.stringify(body),
    })
  } catch {
    throw new ApiError(0, "Can't reach the server. Is the backend running?")
  }

  const data: unknown = response.status === 204 ? null : await response.json().catch(() => null)

  if (!response.ok) {
    // 401 = unknown user id; 403 = real user but not in this group. Either way the
    // saved identity doesn't match reality, so drop it (only if we had one to drop).
    if ((response.status === 401 || response.status === 403) && session) onSessionInvalid?.()
    throw new ApiError(response.status, errorMessage(data, `Request failed (${response.status})`))
  }
  return data as T
}
