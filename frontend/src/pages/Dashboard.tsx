import { useState, type FormEvent } from 'react'
import { Link } from 'react-router-dom'
import { useCurrentPicks, useDeleteMyProgress, useDeletePick, usePickProgress, useUpdateProgress } from '../api/hooks'
import type { BookPick, MemberProgress } from '../api/types'
import { Avatar } from '../components/Avatar'
import { BookCover } from '../components/BookCover'
import { HighlightsSection } from '../components/HighlightsSection'
import { ProgressBar } from '../components/ProgressBar'
import { StarInput } from '../components/StarRating'
import { EmptyState, ErrorNote, PageHeading, Spinner } from '../components/ui'
import { daysSince, formatDate } from '../format'
import { useRequiredSession } from '../useSession'
import { btnPrimary, btnSecondary, cardClass, cardLift, colorFor, inputClass } from '../styles'

export default function Dashboard() {
  const session = useRequiredSession()
  const current = useCurrentPicks(session.groupId)

  if (current.isPending) return <Spinner />
  if (current.isError) return <ErrorNote error={current.error} />

  return (
    <>
      <PageHeading title="Dashboard" />
      {current.data.length === 0 ? (
        <EmptyState title="Nothing on the shelf right now">
          <p>
            Your club isn’t reading anything at the moment.{' '}
            <Link
              to="/vote"
              className="font-semibold text-burgundy-800 underline underline-offset-2 transition-colors duration-200 hover:text-burgundy-900"
            >
              Head to Vote for Next
            </Link>{' '}
            to nominate a book and pick the next one together.
          </p>
        </EmptyState>
      ) : (
        // Stacked, not a side-by-side grid: each section below is already a full
        // cluster (book info, everyone's progress, your own update form, a
        // highlights gallery), so putting two or more next to each other would
        // cram rather than clarify. A generous gap and each section's own book
        // card as its visual anchor keep several books from reading as one blob,
        // whether there's 1, 2, or a handful current at once.
        <div className="space-y-12">
          {current.data.map((pick) => (
            <CurrentPickSection key={pick.id} pick={pick} />
          ))}
        </div>
      )}
    </>
  )
}

/** Everything for one currently-reading book: its own info, its own members'
 * progress, your own update form, its own highlights - entirely independent of
 * any other book the group might also be reading right now. */
function CurrentPickSection({ pick }: { pick: BookPick }) {
  const session = useRequiredSession()
  const progress = usePickProgress(pick.id)
  const mine = progress.data?.find((p) => p.user.id === session.userId)

  return (
    <section aria-labelledby={`pick-title-${pick.id}`} className="space-y-6">
      <CurrentBookCard pick={pick} progress={progress.data} />

      <div>
        {/* h2, a peer of the book title above and of "Update my progress"/
            "Highlights" below - same flat pattern History already uses for a
            past pick's book title + Highlights heading, just repeated once per
            *current* pick here instead of once per past one. */}
        <h2 className="mb-3 font-serif text-xl font-semibold">How everyone’s doing</h2>
        {progress.isPending && <Spinner label="Loading progress…" />}
        {progress.isError && <ErrorNote error={progress.error} />}
        {progress.data && (
          // auto-fit: however many members the group has, they sit side by side
          // while there's room and wrap onto new rows once there isn't (a couple
          // of members fill one row on a wide screen; a larger club wraps to
          // several; a phone gets one column). No column count is hardcoded.
          <div className="grid grid-cols-[repeat(auto-fit,minmax(14rem,1fr))] gap-4">
            {progress.data.map((p) => (
              <MemberCard
                key={p.user.id}
                progress={p}
                total={pick.book.total_pages}
                bookId={pick.book.id}
                isMe={p.user.id === session.userId}
              />
            ))}
          </div>
        )}
      </div>

      {mine && <UpdateForm pick={pick} mine={mine} />}

      <HighlightsSection pickId={pick.id} canAdd />
    </section>
  )
}

function CurrentBookCard({ pick, progress }: { pick: BookPick; progress: MemberProgress[] | undefined }) {
  const { book } = pick
  const days = daysSince(pick.started_at)
  const finishedCount = progress?.filter((p) => p.finished).length
  const totalMembers = progress?.length
  const del = useDeletePick()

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
    <div className={`${cardClass} flex flex-col gap-6 sm:flex-row`}>
      <BookCover book={book} className="w-36 self-center sm:w-44 sm:self-start" />
      <div className="flex flex-1 flex-col">
        <div className="flex flex-wrap items-center gap-2">
          {/* Forest green, used sparingly, marks the two reading-status states
              (currently-reading here, "Finished" on History cards). */}
          <span className="inline-block w-fit rounded-full bg-forest-100 px-2.5 py-0.5 text-xs font-semibold uppercase tracking-wider text-forest-800">
            Currently reading
          </span>
          {finishedCount !== undefined && totalMembers !== undefined && (
            <span className="text-xs text-ink-600">
              {finishedCount} of {totalMembers} finished
            </span>
          )}
        </div>
        <h2 id={`pick-title-${pick.id}`} className="mt-2 font-serif text-3xl font-semibold leading-tight text-ink-900">
          {book.title}
        </h2>
        <p className="mt-1 text-lg text-ink-600">by {book.author}</p>
        <dl className="mt-4 flex flex-wrap gap-x-8 gap-y-2 text-sm">
          <div>
            <dt className="text-ink-600">Length</dt>
            <dd className="font-medium">{book.total_pages ? `${book.total_pages} pages` : 'Unknown'}</dd>
          </div>
          {pick.started_at && (
            <div>
              <dt className="text-ink-600">Started</dt>
              <dd className="font-medium">
                {formatDate(pick.started_at)}
                {days !== null && ` · day ${days + 1}`}
              </dd>
            </div>
          )}
        </dl>
        <div className="mt-auto flex flex-wrap items-center gap-x-5 gap-y-2 pt-5">
          <Link
            to={`/discussion/${pick.id}`}
            className="text-sm font-semibold text-burgundy-800 underline underline-offset-2 transition-colors duration-200 hover:text-burgundy-900"
          >
            Discuss this book →
          </Link>
          <button
            type="button"
            onClick={onDelete}
            disabled={del.isPending}
            className="text-sm font-medium text-ink-500 transition-colors duration-200 hover:text-red-700 disabled:opacity-50"
          >
            {del.isPending ? 'Deleting…' : 'Delete this pick'}
          </button>
        </div>
        {del.isError && (
          <div className="pt-2">
            <ErrorNote error={del.error} />
          </div>
        )}
      </div>
    </div>
  )
}

function MemberCard({
  progress,
  total,
  bookId,
  isMe,
}: {
  progress: MemberProgress
  total: number | null
  bookId: number
  isMe: boolean
}) {
  const { user, current_page, finished } = progress
  return (
    <article className={`${cardClass} ${cardLift} ${isMe ? 'ring-2 ring-burgundy-600/40' : ''}`}>
      <header className="mb-4 flex items-center gap-3">
        <Avatar user={user} />
        <div className="min-w-0">
          <h3 className="truncate font-semibold text-ink-900">
            {user.name}
            {isMe && <span className="ml-2 rounded-full bg-brass-100 px-2 py-0.5 text-xs font-medium text-brass-900">you</span>}
          </h3>
          <p className="text-xs text-ink-600">
            {finished && progress.finished_at
              ? `Finished ${formatDate(progress.finished_at)}`
              : progress.updated_at
                ? `Updated ${formatDate(progress.updated_at)}`
                : 'Hasn’t started yet'}
          </p>
        </div>
      </header>
      {finished ? (
        <p className="flex items-center gap-1.5 text-sm font-semibold text-forest-700">
          <span aria-hidden="true">✓</span> Finished
        </p>
      ) : (
        <ProgressBar page={current_page} total={total} bookId={bookId} barClass={colorFor(user.id).bar} label={user.name} />
      )}
    </article>
  )
}

/** Quick "update my progress / add my thoughts" form, plus the one-way "I
 * finished reading this" action - the per-member replacement for the old
 * group-wide "Mark as finished" button. */
function UpdateForm({ pick, mine }: { pick: BookPick; mine: MemberProgress }) {
  // Two separate mutation instances, not one shared between both actions: the
  // finish toggle and the page/rating/thoughts save are independent things a
  // person can click, and sharing one would leak state between them - clicking
  // "finished" would show "Saved ✓" next to the Save button, or an error from
  // one action would appear to belong to the other. Same reasoning NominationRow
  // uses to keep voting and promoting independent.
  const update = useUpdateProgress(pick.id)
  const finishToggle = useUpdateProgress(pick.id)
  const del = useDeleteMyProgress(pick.id)
  const total = pick.book.total_pages

  // Form state is seeded once from the saved values. It's a string for the page so
  // the field can be emptied while typing without snapping to 0.
  const [page, setPage] = useState(String(mine.current_page))
  const [rating, setRating] = useState<number | null>(mine.rating)
  const [thoughts, setThoughts] = useState(mine.thoughts_note)

  const pageNumber = Number(page)
  const pageValid = page.trim() !== '' && Number.isInteger(pageNumber) && pageNumber >= 0 && (total === null || pageNumber <= total)

  function onSubmit(e: FormEvent) {
    e.preventDefault()
    if (!pageValid) return
    update.mutate({ current_page: pageNumber, rating, thoughts_note: thoughts })
  }

  // Editing after a save clears the "Saved" tick, so it never claims the new value is saved.
  const edited = <T,>(setter: (v: T) => void, value: T) => {
    update.reset()
    setter(value)
  }

  function onFinishToggle() {
    finishToggle.mutate({ finished: !mine.finished })
  }

  function onDelete() {
    if (!window.confirm('Delete your progress on this book? Your page, rating, and thoughts will be cleared.')) return
    del.mutate(undefined, {
      onSuccess: () => {
        // The card itself (MemberCard, above) already reflects the reset the
        // moment the progress query refetches - this just resyncs the form's own
        // local state (seeded once from `mine` on mount, not live) to match, so
        // the inputs don't keep showing values that no longer exist server-side.
        setPage('0')
        setRating(null)
        setThoughts('')
      },
    })
  }

  return (
    <section className={cardClass} aria-labelledby={`update-heading-${pick.id}`}>
      <div className="flex flex-wrap items-center justify-between gap-3">
        {/* id must be unique: several of these can be on the page at once now,
            one per current pick, unlike when there was only ever one. */}
        <h2 id={`update-heading-${pick.id}`} className="font-serif text-xl font-semibold">
          Update my progress
        </h2>
        <div className="flex flex-wrap items-center gap-4">
          {/* Only worth offering once there's actually a saved row to delete -
              mine.updated_at is only set once the caller has saved something
              (see progress.py's _to_out: it's null for the LEFT JOIN default). */}
          {mine.updated_at !== null && (
            <button
              type="button"
              onClick={onDelete}
              disabled={del.isPending}
              className="text-sm font-medium text-ink-500 transition-colors duration-200 hover:text-red-700 disabled:opacity-50"
            >
              {del.isPending ? 'Deleting…' : 'Delete my progress'}
            </button>
          )}
          <button type="button" onClick={onFinishToggle} disabled={finishToggle.isPending} className={btnSecondary}>
            {finishToggle.isPending ? 'Saving…' : mine.finished ? 'Undo "finished"' : 'I finished reading this ✓'}
          </button>
        </div>
      </div>
      {finishToggle.isError && (
        <div className="mt-3">
          <ErrorNote error={finishToggle.error} />
        </div>
      )}
      {del.isError && (
        <div className="mt-3">
          <ErrorNote error={del.error} />
        </div>
      )}
      {mine.finished && (
        <p role="status" className="mt-3 text-sm font-medium text-forest-700">
          You’ve marked this one finished. Once everyone has, it moves to History on its own.
        </p>
      )}
      <form onSubmit={onSubmit} className="mt-4 grid gap-5 md:grid-cols-[minmax(0,16rem)_1fr]">
        <div className="space-y-5">
          <div>
            <label htmlFor={`page-${pick.id}`} className="mb-1 block text-sm font-medium">
              I’m on page{total !== null && <span className="font-normal text-ink-600"> (of {total})</span>}
            </label>
            <input
              id={`page-${pick.id}`}
              type="number"
              inputMode="numeric"
              min={0}
              max={total ?? undefined}
              value={page}
              onChange={(e) => edited(setPage, e.target.value)}
              className={inputClass}
            />
            {!pageValid && (
              <p role="alert" className="mt-1 text-xs text-red-700">
                Enter a page number{total !== null && ` from 0 to ${total}`}.
              </p>
            )}
          </div>
          <div>
            <span className="mb-1 block text-sm font-medium">My rating</span>
            <StarInput value={rating} onChange={(v) => edited(setRating, v)} />
          </div>
        </div>
        <div className="flex flex-col">
          <label htmlFor={`thoughts-${pick.id}`} className="mb-1 block text-sm font-medium">
            My thoughts
          </label>
          <textarea
            id={`thoughts-${pick.id}`}
            rows={4}
            maxLength={5000}
            value={thoughts}
            onChange={(e) => edited(setThoughts, e.target.value)}
            placeholder="What do you think so far? Your notes appear on the History page once the club has finished the book."
            className={`${inputClass} flex-1`}
          />
        </div>
        <div className="flex flex-wrap items-center gap-3 md:col-span-2">
          <button type="submit" disabled={!pageValid || update.isPending} className={btnPrimary}>
            {update.isPending ? 'Saving…' : 'Save'}
          </button>
          {update.isSuccess && (
            <span role="status" className="text-sm font-medium text-forest-700">
              Saved ✓
            </span>
          )}
          {update.isError && <ErrorNote error={update.error} />}
        </div>
      </form>
    </section>
  )
}
