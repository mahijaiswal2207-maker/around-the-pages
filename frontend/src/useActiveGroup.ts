import { createContext, useContext } from 'react'
import type { ActiveGroup } from './activeGroup'

export interface ActiveGroupContextValue {
  activeGroup: ActiveGroup | null
  setActiveGroup: (group: ActiveGroup) => void
  clearGroup: () => void
}

export const ActiveGroupContext = createContext<ActiveGroupContextValue | null>(null)

export function useActiveGroupContext(): ActiveGroupContextValue {
  const ctx = useContext(ActiveGroupContext)
  if (!ctx) throw new Error('useActiveGroupContext must be used inside <GroupProvider>')
  return ctx
}

/** For pages that only render behind <RequireGroup>, so activeGroup always exists. */
export function useRequiredActiveGroup(): ActiveGroup {
  const { activeGroup } = useActiveGroupContext()
  if (!activeGroup) throw new Error('useRequiredActiveGroup used without an active group')
  return activeGroup
}
