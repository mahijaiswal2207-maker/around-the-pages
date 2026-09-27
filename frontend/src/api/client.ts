const BASE_URL = (import.meta.env.VITE_API_URL ?? 'http://localhost:8000').replace(/\/$/, '')

export class ApiError extends Error {
  status: number
  constructor(status: number, message: string) {
    super(message)
    this.name = 'ApiError'
    this.status = status
  }
}

// Identity lives in an httpOnly cookie the backend sets on login (see
// backend/app/routers/auth.py) - this file never reads or sends it directly,
// `credentials: 'include'` below is what makes the browser attach it automatically.
// A 401 and a 403 mean two different things now that a signed-in account can
// belong to several clubs (see backend/app/deps.py):
//   401  the cookie is missing/expired/invalid - not signed in at all, full stop.
//   403  signed in fine, but not a member of whichever group this request was
//        about - the account is still good, just this club membership isn't.
// AuthProvider/useActiveGroup register their own handler for whichever one they
// care about, so each can react appropriately (sign all the way out vs. just
// drop the now-invalid "active club" and send the user back to the club picker)
// instead of one handler trying to do both jobs.
let onAuthInvalid: (() => void) | null = null
let onGroupInvalid: (() => void) | null = null
export function setAuthInvalidHandler(handler: (() => void) | null) {
  onAuthInvalid = handler
}
export function setGroupInvalidHandler(handler: (() => void) | null) {
  onGroupInvalid = handler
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

  let response: Response
  try {
    response = await fetch(url, {
      method,
      headers,
      body: body === undefined ? undefined : JSON.stringify(body),
      // Required for the browser to send/accept the auth cookie on a
      // cross-origin request (frontend and backend are different ports even in
      // dev - see backend/app/main.py's CORS setup for the matching server side
      // of this, allow_credentials=True).
      credentials: 'include',
    })
  } catch {
    throw new ApiError(0, "Can't reach the server. Is the backend running?")
  }

  const data: unknown = response.status === 204 ? null : await response.json().catch(() => null)

  if (!response.ok) {
    // /auth/* requests never trigger the global handlers below, even on a 401:
    // every one of them is already handled entirely locally by whichever
    // mutation/query called it (Login.tsx shows its own 401 inline; useMe's
    // callers just read `user: null`), and none of them represent an
    // *already-signed-in* session going bad - which is the only thing
    // onAuthInvalid/onGroupInvalid exist to react to. Without this, a plain
    // wrong-password attempt on the login form - a 401 from /auth/login, with
    // no session to invalidate in the first place - fired the same global
    // "clear everything" side effect as a real expired session, and could
    // race a very next, successful login: the wrong attempt's deferred
    // clear() landing after the right attempt's cache write, wiping it out
    // again. Caught by a real browser test deliberately trying a wrong
    // password immediately before a correct one - nothing at the unit level
    // exercises two requests racing like that.
    const isAuthRoute = path.startsWith('/auth/')
    if (!isAuthRoute && response.status === 401) {
      // Deferred with setTimeout (a macrotask), not called inline: this is
      // itself the response handler for whichever request just 401'd -
      // calling onAuthInvalid synchronously (it calls queryClient.clear())
      // was tearing that query back down before TanStack Query had finished
      // recording its own rejection, restarting it before it ever settled -
      // an infinite "permanently loading" loop. setTimeout guarantees every
      // microtask this rejection triggers, including that recording, has
      // already run first.
      setTimeout(() => onAuthInvalid?.(), 0)
    }
    if (!isAuthRoute && response.status === 403) setTimeout(() => onGroupInvalid?.(), 0)
    throw new ApiError(response.status, errorMessage(data, `Request failed (${response.status})`))
  }
  return data as T
}
