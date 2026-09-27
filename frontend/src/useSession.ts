// A thin convenience layer combining "who's signed in" (useAuth.ts, from the
// httpOnly cookie via GET /auth/me) and "which club is active right now"
// (useActiveGroup.ts, a per-browser preference in localStorage) into the one
// shape most pages actually want - the same shape this hook returned back
// when a single passwordless join set both at once. Keeping that shape here
// meant Dashboard/Discussion/History/Vote/HighlightsSection/Layout/Settings -
// every page written against `useRequiredSession()` before this round - didn't
// need to change at all when identity and club membership split into two
// independent, real things.
import { useRequiredUser } from './useAuth'
import { useRequiredActiveGroup } from './useActiveGroup'

export interface Session {
  userId: number
  groupId: number
  name: string
  groupName: string
  inviteCode: string
}

/** For pages that only render behind <RequireAuth> and <RequireGroup>, so
 * every field here always exists - no null-checking at every call site. */
export function useRequiredSession(): Session {
  const user = useRequiredUser()
  const group = useRequiredActiveGroup()
  return {
    userId: user.id,
    name: user.name,
    groupId: group.groupId,
    groupName: group.groupName,
    inviteCode: group.inviteCode,
  }
}
