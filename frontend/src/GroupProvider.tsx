import { useCallback, useEffect, useMemo, useState, type ReactNode } from 'react'
import { setGroupInvalidHandler } from './api/client'
import { type ActiveGroup, clearActiveGroup, loadActiveGroup, saveActiveGroup } from './activeGroup'
import { ActiveGroupContext } from './useActiveGroup'

/**
 * Which club is currently being viewed. Separate from AuthProvider on purpose:
 * a 401 (not signed in - see AuthProvider) and a 403 (signed in, but not a
 * member of whichever club this request was scoped to - see api/client.ts)
 * call for different reactions. Losing the active club here never signs
 * anyone out; it just sends them back to the club picker (JoinClub.tsx) to
 * choose again, the same as a first-time visitor with no clubs yet.
 */
export function GroupProvider({ children }: { children: ReactNode }) {
  const [activeGroup, setActiveGroupState] = useState<ActiveGroup | null>(loadActiveGroup)

  const setActiveGroup = useCallback((group: ActiveGroup) => {
    saveActiveGroup(group)
    setActiveGroupState(group)
  }, [])

  const clearGroup = useCallback(() => {
    clearActiveGroup()
    setActiveGroupState(null)
  }, [])

  useEffect(() => {
    setGroupInvalidHandler(clearGroup)
    return () => setGroupInvalidHandler(null)
  }, [clearGroup])

  const value = useMemo(
    () => ({ activeGroup, setActiveGroup, clearGroup }),
    [activeGroup, setActiveGroup, clearGroup],
  )
  return <ActiveGroupContext.Provider value={value}>{children}</ActiveGroupContext.Provider>
}
