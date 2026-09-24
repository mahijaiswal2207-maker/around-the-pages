import { useState } from 'react'
import { Link } from 'react-router-dom'
import { useDeletePick, usePastPicks, usePickProgress } from '../api/hooks'
import type { BookPick, MemberProgress } from '../api/types'
import { Avatar } from '../components/Avatar'
import { BookCover } from '../components/BookCover'
import { HighlightsSection } from '../components/HighlightsSection'
import { Stars } from '../components/StarRating'
import { EmptyState, ErrorNote, PageHeading, Spinner } from '../components/ui'
import { formatDate } from '../format'
import { useRequiredSession } from '../useSession'
import { cardClass, cardLift } from '../styles'

export default function History() {
  const session = useRequiredSession()
  const past = usePastPicks(session.groupId)

  if (past.isPending) return <Spinner />
  if (past.isError) return <ErrorNote error={past.error} />

  return (
    <>
      <PageHeading title="History" />
      {past.data.length === 0 ? (
        <EmptyState title="No finished books yet">
          <p>
            When your club finishes a book, it lands here with everyone’s ratings and thoughts. Mark the current book as
            finished from the{' '}
            <Link
              to="/"
              className="font-semibold text-burgundy-800 underline underline-offset-2 transition-colors duration-200 hover:text-burgundy-900"
            >
              Dashboard
            </Link>
            .
          </p>
        </EmptyState>
      ) : (
        <div className="grid gap-6 lg:grid-cols-2">
          {past.data.map((pick) => (
            <PastPickCard key={pick.id} pick={pick} />
          ))}
        </div>
      )}
    </>
  )
}

// Each card loads its own members' ratings. That's one request per past book, which is
// fine for a club (a handful of books a year); if history grew large, the better fix
// would be a single endpoint that returns picks with their progress attached.
function PastPickCard({ pick }: { pick: BookPick }) {
  const progress = usePickProgress(pick.id)
  const { book } = pick
  const del = useDeletePick()

  const rated = progress.data?.filter((p) => p.rating !== null) ?? []
  const average = rated.length ? rated.reduce((sum, p) => sum + (p.rating ?? 0), 0) / rated.length : null

  function onDelete() {
    if (
      window.confirm(
        `This will permanently delete “${book.title}” and all progress, comments, and highlights from it. This can’t be undone.`,
      )
    ) {
      del.mutate(pick.id)
    }
  }

  return (
    <article className={`${cardClass} ${cardLift}`}>
      <header className="flex gap-4">
        <BookCover book={book} className="w-24 shrink-0" />
        <div className="min-w-0 flex-1">
          <div className="flex flex-wrap items-start justify-between gap-x-3 gap-y-1">
            {/* Forest green again, the softer/settled variant of the Dashboard's
                "Currently reading" tag: same status-tag language, past tense. */}
            <span className="inline-block w-fit rounded-full border border-forest-200 bg-forest-50 px-2.5 py-0.5 text-xs font-semibold uppercase tracking-wider text-forest-700">
              Finished
            </span>
            <button
              type="button"
              onClick={onDelete}
              disabled={del.isPending}
              className="text-xs font-medium text-ink-500 transition-colors duration-200 hover:text-red-700 disabled:opacity-50"
            >
              {del.isPending ? 'Deleting…' : 'Delete this pick'}
            </button>
          </div>
          <h2 className="mt-1.5 font-serif text-xl font-semibold leading-snug text-ink-900">{book.title}</h2>
          <p className="text-ink-600">by {book.author}</p>
          <p className="mt-2 text-sm text-ink-600">
            {pick.started_at && formatDate(pick.started_at)}
            {pick.started_at && pick.finished_at && ' → '}
            {pick.finished_at && formatDate(pick.finished_at)}
          </p>
          {average !== null && (
            <p className="mt-2 text-sm text-ink-600">
              Club average <span className="font-semibold text-ink-900">{average.toFixed(1)}</span> / 5
            </p>
          )}
          {del.isError && (
            <div className="mt-2">
              <ErrorNote error={del.error} />
            </div>
          )}
        </div>
      </header>

      <div className="mt-5">
        {progress.isPending && <Spinner label="Loading ratings…" />}
        {progress.isError && <ErrorNote error={progress.error} />}
        {progress.data && (
          // auto-fit, same approach as the Dashboard's progress bars: one card per
          // member, as many per row as fit, wrapping rather than a column count
          // tuned for any particular club size.
          <ul className="grid grid-cols-[repeat(auto-fit,minmax(13rem,1fr))] gap-3">
            {progress.data.map((p) => (
              <MemberOpinion key={p.user.id} progress={p} />
            ))}
          </ul>
        )}
      </div>

      <div className="mt-5">
        {/* Read-only here: past picks only show what was already shared, no "Add
            highlight" affordance - that only makes sense while a book is current. */}
        <HighlightsSection pickId={pick.id} canAdd={false} />
      </div>
    </article>
  )
}

const LONG_NOTE = 180

function MemberOpinion({ progress }: { progress: MemberProgress }) {
  const [expanded, setExpanded] = useState(false)
  const note = progress.thoughts_note.trim()
  const isLong = note.length > LONG_NOTE

  return (
    <li className="rounded-xl bg-ink-50 p-3">
      <div className="flex items-center gap-2">
        <Avatar user={progress.user} size="sm" />
        <span className="truncate text-sm font-semibold text-ink-900">{progress.user.name}</span>
      </div>
      <div className="mt-1.5">
        <Stars rating={progress.rating} />
      </div>
      {note ? (
        <>
          <p className={`mt-1.5 whitespace-pre-wrap break-words text-sm text-ink-700 ${expanded ? '' : 'line-clamp-4'}`}>
            {note}
          </p>
          {isLong && (
            <button
              type="button"
              onClick={() => setExpanded(!expanded)}
              className="mt-1 text-xs font-semibold text-burgundy-800 transition-colors duration-200 hover:underline"
            >
              {expanded ? 'Show less' : 'Read more'}
            </button>
          )}
        </>
      ) : (
        <p className="mt-1.5 text-sm italic text-ink-500">No thoughts shared</p>
      )}
    </li>
  )
}
