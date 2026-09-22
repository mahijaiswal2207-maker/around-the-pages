import { useMutation } from '@tanstack/react-query'
import { useState, type FormEvent } from 'react'
import { Navigate, useSearchParams } from 'react-router-dom'
import { api } from '../api/client'
import { useGroupLookup } from '../api/hooks'
import type { Group, JoinResponse } from '../api/types'
import { BookshelfBackdrop } from '../components/BookshelfBackdrop'
import { CornerFlourish } from '../components/CornerFlourish'
import { ErrorNote } from '../components/ui'
import { useSession } from '../useSession'
import { btnPrimary, inputClass } from '../styles'

type Mode = 'join' | 'create' | 'recover'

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

  // "Forgot your invite code?" recovery form state, kept separate from the join
  // form above so switching modes never clobbers what's already been typed.
  const [recoverGroupName, setRecoverGroupName] = useState('')
  const [recoverName, setRecoverName] = useState('')
  const [justRecovered, setJustRecovered] = useState(false)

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

  const lookup = useGroupLookup()

  // Signed in already (just now, or they typed /join by hand): go to the dashboard.
  if (session) return <Navigate to="/" replace />

  function onSubmit(e: FormEvent) {
    e.preventDefault()
    submit.mutate()
  }

  function onRecoverSubmit(e: FormEvent) {
    e.preventDefault()
    lookup.mutate(
      { group_name: recoverGroupName, member_name: recoverName },
      {
        onSuccess: (group) => {
          // Hand off straight into the join form, pre-filled: recovering the code is
          // a means to an end, not something to make someone re-type.
          setInviteCode(group.invite_code)
          setName(recoverName)
          setMode('join')
          setJustRecovered(true)
        },
      },
    )
  }

  return (
    <div className="relative flex min-h-screen items-center justify-center overflow-hidden px-4 py-10">
      {/* Muted, low in the viewport, behind everything: a backdrop suggestion of a
          shelf of books rather than a literal photo, so it never competes with the
          form sitting on its own opaque card above it. */}
      <BookshelfBackdrop className="pointer-events-none absolute inset-x-0 bottom-0 h-56 w-full opacity-40 sm:h-72" />

      <div className="relative w-full max-w-md">
        <div className="mb-8 text-center">
          <p className="text-4xl" aria-hidden="true">
            📚
          </p>
          <h1 className="mt-2 font-serif text-3xl font-semibold tracking-tight text-ink-900">Around the Pages</h1>
          <p className="mt-2 text-ink-600">
            {mode === 'join' && 'Enter your club’s invite code and your name to jump in.'}
            {mode === 'create' && 'Start a new club, then share its invite code with your friends.'}
            {mode === 'recover' && 'Enter your club’s name and the name you joined with, and we’ll look up your invite code.'}
          </p>
        </div>

        {mode === 'recover' ? (
          <form
            onSubmit={onRecoverSubmit}
            className="relative rounded-2xl border border-brass-200 bg-parchment-card p-6 shadow-sm space-y-4"
          >
            <CornerFlourish className="absolute -left-1 -top-1 h-8 w-8" />
            <CornerFlourish flip className="absolute -right-1 -top-1 h-8 w-8" />
            <div>
              <label htmlFor="recover-group" className="mb-1 block text-sm font-medium">
                Club name
              </label>
              <input
                id="recover-group"
                value={recoverGroupName}
                onChange={(e) => setRecoverGroupName(e.target.value)}
                required
                maxLength={120}
                placeholder="e.g. The Thursday Readers"
                className={inputClass}
              />
            </div>
            <div>
              <label htmlFor="recover-name" className="mb-1 block text-sm font-medium">
                Your name
              </label>
              <input
                id="recover-name"
                value={recoverName}
                onChange={(e) => setRecoverName(e.target.value)}
                required
                maxLength={80}
                autoComplete="given-name"
                placeholder="The name you joined with"
                className={inputClass}
              />
            </div>

            {lookup.isError && <ErrorNote error={lookup.error} />}

            <button type="submit" disabled={lookup.isPending} className={`${btnPrimary} w-full`}>
              {lookup.isPending ? 'Looking…' : 'Find my invite code'}
            </button>
          </form>
        ) : (
          <form
            onSubmit={onSubmit}
            className="relative rounded-2xl border border-brass-200 bg-parchment-card p-6 shadow-sm space-y-4"
          >
            <CornerFlourish className="absolute -left-1 -top-1 h-8 w-8" />
            <CornerFlourish flip className="absolute -right-1 -top-1 h-8 w-8" />
            {mode === 'join' ? (
              <div>
                <label htmlFor="code" className="mb-1 block text-sm font-medium">
                  Invite code
                </label>
                <input
                  id="code"
                  value={inviteCode}
                  onChange={(e) => {
                    setInviteCode(e.target.value.toUpperCase())
                    setJustRecovered(false) // they're editing it themselves now
                  }}
                  required
                  autoComplete="off"
                  autoCapitalize="characters"
                  spellCheck={false}
                  placeholder="e.g. 9QUNCMU3"
                  className={`${inputClass} font-mono tracking-widest`}
                />
                {justRecovered && (
                  <p role="status" className="mt-1.5 text-xs font-medium text-forest-700">
                    Found it! Your invite code is filled in above.
                  </p>
                )}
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
                <p className="mt-1.5 text-xs text-ink-600">
                  Been here before? Use the same name to pick up where you left off.
                </p>
              )}
            </div>

            {submit.isError && <ErrorNote error={submit.error} />}

            <button type="submit" disabled={submit.isPending} className={`${btnPrimary} w-full`}>
              {submit.isPending ? 'One moment…' : mode === 'join' ? 'Join club' : 'Create club'}
            </button>
          </form>
        )}

        <p className="mt-5 text-center text-sm text-ink-600">
          {mode === 'recover' ? (
            <button
              type="button"
              onClick={() => {
                setMode('join')
                lookup.reset()
              }}
              className="font-semibold text-burgundy-800 underline underline-offset-2 transition-colors duration-200 hover:text-burgundy-900"
            >
              Back to joining
            </button>
          ) : (
            <>
              {mode === 'join' ? 'No club yet?' : 'Already have an invite code?'}{' '}
              <button
                type="button"
                onClick={() => {
                  setMode(mode === 'join' ? 'create' : 'join')
                  submit.reset()
                }}
                className="font-semibold text-burgundy-800 underline underline-offset-2 transition-colors duration-200 hover:text-burgundy-900"
              >
                {mode === 'join' ? 'Start a new club' : 'Join with a code'}
              </button>
            </>
          )}
        </p>

        {mode === 'join' && (
          <p className="mt-2 text-center text-sm">
            <button
              type="button"
              onClick={() => {
                setRecoverName(name) // carry over whatever name they'd already typed
                setMode('recover')
                lookup.reset()
              }}
              className="text-ink-600 underline underline-offset-2 transition-colors duration-200 hover:text-ink-800"
            >
              Forgot your invite code?
            </button>
          </p>
        )}
      </div>
    </div>
  )
}
