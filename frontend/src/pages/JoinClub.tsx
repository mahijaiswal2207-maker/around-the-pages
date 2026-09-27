import { useEffect, useRef, useState, type FormEvent } from 'react'
import { useNavigate, useSearchParams } from 'react-router-dom'
import { useCreateGroup, useJoinGroupByCode, useLogout, useMyGroups } from '../api/hooks'
import type { Group } from '../api/types'
import { BookshelfBackdrop } from '../components/BookshelfBackdrop'
import { CornerFlourish } from '../components/CornerFlourish'
import { ErrorNote, Spinner } from '../components/ui'
import { useActiveGroupContext } from '../useActiveGroup'
import { useAuth, useRequiredUser } from '../useAuth'
import { btnPrimary, btnSecondary, cardClass, cardLift, inputClass } from '../styles'

type Mode = 'join' | 'create'

/**
 * The post-login gate: pick which club to view (a signed-in account can
 * belong to several - see GET /groups/mine), join a new one by invite code, or
 * start one from scratch. Reached whenever RequireGroup finds no active club
 * chosen yet - a brand-new account, or one whose previously-active club just
 * came back 403 (see api/client.ts's onGroupInvalid) - not only right after
 * registering.
 */
export default function JoinClub() {
  const user = useRequiredUser()
  const { signOut } = useAuth()
  const { activeGroup, setActiveGroup } = useActiveGroupContext()
  const navigate = useNavigate()
  const logout = useLogout()
  const groups = useMyGroups()
  const [params] = useSearchParams()

  const [mode, setMode] = useState<Mode>('join')
  // ?code=ABCD1234 lets someone share a link that pre-fills the invite code.
  const [inviteCode, setInviteCode] = useState(params.get('code') ?? '')
  const [clubName, setClubName] = useState('')

  const join = useJoinGroupByCode()
  const create = useCreateGroup()

  // A solo club is the common case (most people are in exactly one) - skip the
  // picker entirely and go straight in, the same "common case feels instant"
  // reasoning the old passwordless Join.tsx used. Guarded to fire once, and
  // only when nothing was already active: a deliberate visit here (e.g. to add
  // a second club from Settings) shouldn't get yanked back out before the
  // person can do anything.
  const autoSelected = useRef(false)
  useEffect(() => {
    if (!autoSelected.current && !activeGroup && groups.data?.length === 1) {
      autoSelected.current = true
      selectGroup(groups.data[0])
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [groups.data, activeGroup])

  function selectGroup(group: Group) {
    setActiveGroup({ groupId: group.id, groupName: group.name, inviteCode: group.invite_code })
    navigate('/')
  }

  function onJoinSubmit(e: FormEvent) {
    e.preventDefault()
    join.mutate(inviteCode.trim(), { onSuccess: selectGroup })
  }

  function onCreateSubmit(e: FormEvent) {
    e.preventDefault()
    create.mutate(clubName, { onSuccess: selectGroup })
  }

  function onSignOut() {
    // onSettled, not onSuccess: see Layout.tsx's onSignOut for why the order
    // (server-side cookie clear, then local state clear) matters, and why a
    // failed request still shouldn't leave someone stuck signed in locally.
    logout.mutate(undefined, { onSettled: signOut })
  }

  return (
    <div className="relative flex min-h-screen items-center justify-center overflow-hidden px-4 py-10">
      <BookshelfBackdrop className="pointer-events-none absolute inset-x-0 bottom-0 h-56 w-full opacity-40 sm:h-72" />

      <div className="relative w-full max-w-lg">
        <div className="mb-8 text-center">
          <p className="text-4xl" aria-hidden="true">
            📚
          </p>
          <h1 className="mt-2 font-serif text-3xl font-semibold tracking-tight text-ink-900">
            {groups.data && groups.data.length > 0 ? 'Choose your club' : 'Join your first club'}
          </h1>
          <p className="mt-2 text-ink-600">
            Signed in as {user.name}.{' '}
            <button type="button" onClick={onSignOut} className="underline underline-offset-2 hover:text-ink-800">
              Sign out
            </button>
          </p>
        </div>

        {groups.isPending && <Spinner label="Loading your clubs…" />}
        {groups.isError && <ErrorNote error={groups.error} />}

        {groups.data && groups.data.length > 0 && (
          <ul className="mb-6 space-y-2">
            {groups.data.map((g) => (
              <li key={g.id} className={`${cardClass} ${cardLift} flex items-center justify-between gap-3 !p-4`}>
                <div className="min-w-0">
                  <p className="truncate font-serif font-semibold text-ink-900">{g.name}</p>
                  {activeGroup?.groupId === g.id && <p className="text-xs font-medium text-forest-700">Currently viewing</p>}
                </div>
                {activeGroup?.groupId !== g.id && (
                  <button type="button" onClick={() => selectGroup(g)} className={`${btnSecondary} shrink-0`}>
                    Switch to this club
                  </button>
                )}
              </li>
            ))}
          </ul>
        )}

        <div className="relative rounded-2xl border border-brass-200 bg-parchment-card p-6 shadow-sm">
          <CornerFlourish className="absolute -left-1 -top-1 h-8 w-8" />
          <CornerFlourish flip className="absolute -right-1 -top-1 h-8 w-8" />
          <h2 className="mb-4 font-serif text-xl font-semibold text-ink-900">
            {mode === 'join' ? 'Join with an invite code' : 'Start a new club'}
          </h2>

          {mode === 'join' ? (
            <form onSubmit={onJoinSubmit} className="space-y-4">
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
              {join.isError && <ErrorNote error={join.error} />}
              <button type="submit" disabled={join.isPending} className={`${btnPrimary} w-full`}>
                {join.isPending ? 'Joining…' : 'Join club'}
              </button>
            </form>
          ) : (
            <form onSubmit={onCreateSubmit} className="space-y-4">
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
              {create.isError && <ErrorNote error={create.error} />}
              <button type="submit" disabled={create.isPending} className={`${btnPrimary} w-full`}>
                {create.isPending ? 'Creating…' : 'Create club'}
              </button>
            </form>
          )}

          <p className="mt-4 text-center text-sm">
            {mode === 'join' ? 'No club yet?' : 'Already have an invite code?'}{' '}
            <button
              type="button"
              onClick={() => setMode(mode === 'join' ? 'create' : 'join')}
              className="font-semibold text-burgundy-800 underline underline-offset-2 hover:text-burgundy-900"
            >
              {mode === 'join' ? 'Start a new club' : 'Join with a code'}
            </button>
          </p>
        </div>
      </div>
    </div>
  )
}
