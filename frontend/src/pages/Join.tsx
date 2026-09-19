import { useMutation } from '@tanstack/react-query'
import { useState, type FormEvent } from 'react'
import { Navigate, useSearchParams } from 'react-router-dom'
import { api } from '../api/client'
import type { Group, JoinResponse } from '../api/types'
import { ErrorNote } from '../components/ui'
import { useSession } from '../useSession'
import { btnPrimary, inputClass } from '../styles'

type Mode = 'join' | 'create'

/**
 * The front door. There's no sign-up or password: you type the club's invite code and
 * a name, the server hands back a user_id, and we keep it in localStorage (see
 * session.ts and backend/app/deps.py for why that's enough for a private club).
 */
export default function Join() {
  const { session, signIn } = useSession()
  const [params] = useSearchParams()

  const [mode, setMode] = useState<Mode>('join')
  // ?code=ABCD1234 lets someone share a link that pre-fills the invite code.
  const [inviteCode, setInviteCode] = useState(params.get('code') ?? '')
  const [name, setName] = useState('')
  const [clubName, setClubName] = useState('')

  const submit = useMutation({
    mutationFn: async () => {
      let code = inviteCode.trim()
      if (mode === 'create') {
        // Creating a club is just "make the group, then join it like anyone else".
        const group = await api<Group>('/groups', { method: 'POST', body: { name: clubName } })
        code = group.invite_code
      }
      return api<JoinResponse>(`/groups/${encodeURIComponent(code)}/join`, {
        method: 'POST',
        body: { name },
      })
    },
    onSuccess: (joined) => {
      signIn({
        userId: joined.user_id,
        groupId: joined.group_id,
        name: joined.name,
        groupName: joined.group_name,
        inviteCode: joined.invite_code,
      })
      // No explicit redirect: saving the session flips the guard below, which sends
      // us to the dashboard. One redirect path, whether you just joined or arrived signed in.
    },
  })

  // Signed in already (just now, or they typed /join by hand): go to the dashboard.
  if (session) return <Navigate to="/" replace />

  function onSubmit(e: FormEvent) {
    e.preventDefault()
    submit.mutate()
  }

  return (
    <div className="flex min-h-screen items-center justify-center px-4 py-10">
      <div className="w-full max-w-md">
        <div className="mb-8 text-center">
          <p className="text-4xl" aria-hidden="true">
            📚
          </p>
          <h1 className="mt-2 font-serif text-3xl font-semibold tracking-tight">Book Club Dashboard</h1>
          <p className="mt-2 text-stone-600">
            {mode === 'join'
              ? 'Enter your club’s invite code and your name to jump in.'
              : 'Start a new club, then share its invite code with your friends.'}
          </p>
        </div>

        <form onSubmit={onSubmit} className="space-y-4 rounded-2xl border border-stone-200 bg-white p-6 shadow-sm">
          {mode === 'join' ? (
            <div>
              <label htmlFor="code" className="mb-1 block text-sm font-medium">
                Invite code
              </label>
              <input
                id="code"
                value={inviteCode}
                onChange={(e) => setInviteCode(e.target.value.toUpperCase())}
                required
                autoComplete="off"
                autoCapitalize="characters"
                spellCheck={false}
                placeholder="e.g. 9QUNCMU3"
                className={`${inputClass} font-mono tracking-widest`}
              />
            </div>
          ) : (
            <div>
              <label htmlFor="club" className="mb-1 block text-sm font-medium">
                Club name
              </label>
              <input
                id="club"
                value={clubName}
                onChange={(e) => setClubName(e.target.value)}
                required
                maxLength={120}
                placeholder="e.g. The Thursday Readers"
                className={inputClass}
              />
            </div>
          )}

          <div>
            <label htmlFor="name" className="mb-1 block text-sm font-medium">
              Your name
            </label>
            <input
              id="name"
              value={name}
              onChange={(e) => setName(e.target.value)}
              required
              maxLength={80}
              autoComplete="given-name"
              placeholder="How the club should see you"
              className={inputClass}
            />
            {mode === 'join' && (
              <p className="mt-1.5 text-xs text-stone-500">
                Been here before? Use the same name to pick up where you left off.
              </p>
            )}
          </div>

          {submit.isError && <ErrorNote error={submit.error} />}

          <button type="submit" disabled={submit.isPending} className={`${btnPrimary} w-full`}>
            {submit.isPending ? 'One moment…' : mode === 'join' ? 'Join club' : 'Create club'}
          </button>
        </form>

        <p className="mt-5 text-center text-sm text-stone-600">
          {mode === 'join' ? 'No club yet?' : 'Already have an invite code?'}{' '}
          <button
            type="button"
            onClick={() => {
              setMode(mode === 'join' ? 'create' : 'join')
              submit.reset()
            }}
            className="font-semibold text-amber-800 underline underline-offset-2 hover:text-amber-900"
          >
            {mode === 'join' ? 'Start a new club' : 'Join with a code'}
          </button>
        </p>
      </div>
    </div>
  )
}
