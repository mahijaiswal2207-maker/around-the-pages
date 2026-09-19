import { useQueryClient } from '@tanstack/react-query'
import { useCallback, useEffect, useMemo, useState, type ReactNode } from 'react'
import { setSessionInvalidHandler } from './api/client'
import { clearSession, loadSession, saveSession, type Session } from './session'
import { SessionContext } from './useSession'

export function SessionProvider({ children }: { children: ReactNode }) {
  const queryClient = useQueryClient()
  const [session, setSession] = useState<Session | null>(loadSession)

  const signIn = useCallback((s: Session) => {
    saveSession(s)
    setSession(s)
  }, [])

  const signOut = useCallback(() => {
    clearSession()
    setSession(null)
    // Cached answers belong to the previous identity (e.g. spoiler gating depends on
    // *who* is asking), so never let them leak into the next person's session.
    queryClient.clear()
  }, [queryClient])

  // Lets the API client sign us out when the server says our saved identity is stale.
  useEffect(() => {
    setSessionInvalidHandler(signOut)
    return () => setSessionInvalidHandler(null)
  }, [signOut])

  const value = useMemo(() => ({ session, signIn, signOut }), [session, signIn, signOut])
  return <SessionContext.Provider value={value}>{children}</SessionContext.Provider>
}
