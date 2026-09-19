// The "session" is just what the join flow gave us, kept in localStorage.
//
// There are no passwords or tokens (see backend/app/deps.py for why): the browser
// remembers who you are by holding your user_id, and sends it with every request.
// Clearing this key is the same as logging out; joining again with the same name
// gets you the same user_id back.

export interface Session {
  userId: number
  groupId: number
  // Display-only conveniences so the header doesn't need a request to render.
  name: string
  groupName: string
  inviteCode: string
}

const KEY = 'bookclub.session'

export function loadSession(): Session | null {
  try {
    const raw = localStorage.getItem(KEY)
    if (!raw) return null
    const s = JSON.parse(raw) as Partial<Session>
    // Guard against a hand-edited or old-format value.
    if (typeof s.userId !== 'number' || typeof s.groupId !== 'number') return null
    return {
      userId: s.userId,
      groupId: s.groupId,
      name: s.name ?? '',
      groupName: s.groupName ?? '',
      inviteCode: s.inviteCode ?? '',
    }
  } catch {
    return null // storage blocked (private mode) or corrupt JSON: treat as logged out
  }
}

export function saveSession(session: Session): void {
  try {
    localStorage.setItem(KEY, JSON.stringify(session))
  } catch {
    // If storage is unavailable the app still works for this tab (state lives in
    // React), it just can't remember you after a reload.
  }
}

export function clearSession(): void {
  try {
    localStorage.removeItem(KEY)
  } catch {
    // nothing to clear
  }
}
