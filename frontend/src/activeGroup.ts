// Which club is currently being viewed - a per-browser UI preference, not
// identity (that's the auth cookie now - see useAuth.ts/AuthProvider.tsx). A
// signed-in account can belong to several clubs, so the frontend needs to
// remember which one to show; the backend itself never assumes there's only
// one and re-checks membership on every group-scoped request regardless (see
// backend/app/deps.py's ensure_member) - losing or corrupting this value is
// never a security problem, only a "which page am I on" one.

export interface ActiveGroup {
  groupId: number
  // Display-only conveniences so the header doesn't need a request to render.
  groupName: string
  inviteCode: string
}

const KEY = 'bookclub.activeGroup'

export function loadActiveGroup(): ActiveGroup | null {
  try {
    const raw = localStorage.getItem(KEY)
    if (!raw) return null
    const g = JSON.parse(raw) as Partial<ActiveGroup>
    if (typeof g.groupId !== 'number') return null
    return { groupId: g.groupId, groupName: g.groupName ?? '', inviteCode: g.inviteCode ?? '' }
  } catch {
    return null // storage blocked (private mode) or corrupt JSON: treat as "none chosen"
  }
}

export function saveActiveGroup(group: ActiveGroup): void {
  try {
    localStorage.setItem(KEY, JSON.stringify(group))
  } catch {
    // If storage is unavailable the app still works for this tab (state lives in
    // React), it just can't remember the choice after a reload.
  }
}

export function clearActiveGroup(): void {
  try {
    localStorage.removeItem(KEY)
  } catch {
    // nothing to clear
  }
}
