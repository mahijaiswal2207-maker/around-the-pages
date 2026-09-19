import { createContext, useContext } from 'react'
import type { Session } from './session'

export interface SessionContextValue {
  session: Session | null
  signIn: (session: Session) => void
  signOut: () => void
}

export const SessionContext = createContext<SessionContextValue | null>(null)

export function useSession(): SessionContextValue {
  const ctx = useContext(SessionContext)
  if (!ctx) throw new Error('useSession must be used inside <SessionProvider>')
  return ctx
}

/** For pages that only render behind <RequireSession>, so the session always exists. */
export function useRequiredSession(): Session {
  const { session } = useSession()
  if (!session) throw new Error('useRequiredSession used without a session')
  return session
}
