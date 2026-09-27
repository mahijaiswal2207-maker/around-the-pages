import { useState } from 'react'
import { Link } from 'react-router-dom'
import { useMembers, useMyGroups } from '../api/hooks'
import { Avatar } from '../components/Avatar'
import { ErrorNote, PageHeading, Spinner } from '../components/ui'
import { formatDate } from '../format'
import { useActiveGroupContext } from '../useActiveGroup'
import { useRequiredSession } from '../useSession'
import { btnPrimary, btnSecondary, cardClass, cardLift } from '../styles'

/**
 * Account/club settings. Three things people come looking for: which clubs
 * they're in (a signed-in account can belong to several - see GET
 * /groups/mine), the active one's invite code, and who else is in it.
 *
 * Reachable only via the signed-in nav (Layout, behind RequireAuth +
 * RequireGroup), so there's no separate membership check here: getting this
 * far already proves the caller is signed in and has an active club, and
 * useRequiredSession supplies which one.
 */
export default function Settings() {
  const session = useRequiredSession()
  const members = useMembers(session.groupId)
  const groups = useMyGroups()
  const { setActiveGroup } = useActiveGroupContext()

  return (
    <>
      <PageHeading title="Settings" />
      <div className="space-y-6">
        {groups.data && groups.data.length > 1 && (
          <section aria-labelledby="clubs-heading" className={cardClass}>
            <h2 id="clubs-heading" className="font-serif text-xl font-semibold">
              Your clubs
            </h2>
            <ul className="mt-4 space-y-2">
              {groups.data.map((g) => (
                <li key={g.id} className={`${cardClass} ${cardLift} flex items-center justify-between gap-3 !p-3`}>
                  <p className="min-w-0 truncate font-medium">{g.name}</p>
                  {g.id === session.groupId ? (
                    <span className="shrink-0 rounded-full bg-forest-100 px-2.5 py-0.5 text-xs font-semibold uppercase tracking-wider text-forest-800">
                      Viewing
                    </span>
                  ) : (
                    <button
                      type="button"
                      onClick={() => setActiveGroup({ groupId: g.id, groupName: g.name, inviteCode: g.invite_code })}
                      className={`${btnSecondary} shrink-0 !px-3 !py-1.5`}
                    >
                      Switch to this club
                    </button>
                  )}
                </li>
              ))}
            </ul>
          </section>
        )}

        <section className={cardClass}>
          <h2 className="font-serif text-xl font-semibold">{session.groupName}</h2>
          <p className="mt-1 text-sm text-ink-600">
            Share this code with friends so they can join your book club.
          </p>
          <InviteCode code={session.inviteCode} />
          <p className="mt-4 text-sm">
            <Link to="/join-club" className="font-semibold text-burgundy-800 underline underline-offset-2 hover:text-burgundy-900">
              Join or start another club
            </Link>
          </p>
        </section>

        <section aria-labelledby="members-heading" className={cardClass}>
          <h2 id="members-heading" className="font-serif text-xl font-semibold">
            Members
          </h2>
          <div className="mt-4">
            {members.isPending && <Spinner label="Loading members…" />}
            {members.isError && <ErrorNote error={members.error} />}
            {members.data && (
              <ul className="divide-y divide-brass-100">
                {members.data.map((m) => (
                  <li key={m.user.id} className="flex items-center gap-3 py-3">
                    <Avatar user={m.user} />
                    <div className="min-w-0">
                      <p className="truncate font-medium">
                        {m.user.name}
                        {m.user.id === session.userId && (
                          <span className="ml-2 rounded-full bg-brass-100 px-2 py-0.5 text-xs font-medium text-brass-900">
                            you
                          </span>
                        )}
                      </p>
                      <p className="text-xs text-ink-600">Joined {formatDate(m.joined_at)}</p>
                    </div>
                  </li>
                ))}
              </ul>
            )}
          </div>
        </section>
      </div>
    </>
  )
}

function InviteCode({ code }: { code: string }) {
  const [copied, setCopied] = useState(false)

  async function copy() {
    try {
      await navigator.clipboard.writeText(code)
      setCopied(true)
      setTimeout(() => setCopied(false), 1500)
    } catch {
      // Clipboard can be blocked (insecure context); the code is still shown on screen.
    }
  }

  return (
    <div className="mt-4 flex flex-wrap items-center gap-3">
      <p aria-label="Invite code" className="rounded-lg bg-brass-100 px-4 py-2 font-mono text-lg tracking-widest">
        {code}
      </p>
      <button type="button" onClick={copy} className={btnPrimary}>
        {copied ? 'Copied ✓' : 'Copy to clipboard'}
      </button>
    </div>
  )
}
