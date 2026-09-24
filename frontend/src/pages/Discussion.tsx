import { useMutation } from '@tanstack/react-query'
import { useState, type FormEvent, type ReactNode } from 'react'
import { Link, Navigate, useParams } from 'react-router-dom'
import {
  revealComment,
  useComments,
  useCurrentPicks,
  useDeleteComment,
  usePick,
  usePickProgress,
  usePostComment,
} from '../api/hooks'
import type { Comment } from '../api/types'
import { Avatar } from '../components/Avatar'
import { BookCover } from '../components/BookCover'
import { EmptyState, ErrorNote, PageHeading, Spinner } from '../components/ui'
import { formatDateTime } from '../format'
import { useRequiredSession } from '../useSession'
import { btnPrimary, btnSecondary, cardClass, cardLift, inputClass } from '../styles'

/**
 * A group can be reading several books at once now, each with its own thread, so
 * "Discussion" in the nav can no longer just mean "the" current book's. This
 * component covers both halves of that:
 *  - /discussion (no id): zero current books -> the old empty state; exactly one
 *    -> skip straight to it, so the common case (most clubs, most of the time)
 *    feels exactly like it did before; more than one -> a small chooser.
 *  - /discussion/:pickId: the actual thread, unchanged from before apart from
 *    reading which pick from the URL instead of assuming there's only one.
 */
export default function Discussion() {
  const { pickId } = useParams()
  return pickId ? <DiscussionThread pickId={Number(pickId)} /> : <DiscussionChooser />
}

function DiscussionChooser() {
  const session = useRequiredSession()
  const current = useCurrentPicks(session.groupId)

  if (current.isPending) return <Spinner />
  if (current.isError) return <ErrorNote error={current.error} />

  if (current.data.length === 0) {
    return (
      <>
        <PageHeading title="Discussion" />
        <EmptyState title="No book to discuss yet">
          <p>
            Once your club starts a book, its thread will live here.{' '}
            <Link
              to="/vote"
              className="font-semibold text-burgundy-800 underline underline-offset-2 transition-colors duration-200 hover:text-burgundy-900"
            >
              Pick the next one
            </Link>
            .
          </p>
        </EmptyState>
      </>
    )
  }

  if (current.data.length === 1) {
    return <Navigate to={`/discussion/${current.data[0].id}`} replace />
  }

  return (
    <>
      <PageHeading title="Discussion" />
      <p className="mb-4 text-ink-600">Your club is reading a few books right now - pick one to open its thread.</p>
      <ul className="space-y-3">
        {current.data.map((pick) => (
          <li key={pick.id} className={`${cardClass} ${cardLift} flex flex-wrap items-center gap-4`}>
            <BookCover book={pick.book} className="w-14 shrink-0" />
            <div className="min-w-0 flex-1">
              <h2 className="font-serif text-lg font-semibold text-ink-900">{pick.book.title}</h2>
              <p className="text-sm text-ink-600">by {pick.book.author}</p>
            </div>
            <Link to={`/discussion/${pick.id}`} className={btnPrimary}>
              Open discussion
            </Link>
          </li>
        ))}
      </ul>
    </>
  )
}

function DiscussionThread({ pickId }: { pickId: number }) {
  const session = useRequiredSession()
  const pickQuery = usePick(pickId)
  const pick = pickQuery.data
  const comments = useComments(pick ? pickId : undefined)
  const progress = usePickProgress(pick ? pickId : undefined)

  if (pickQuery.isPending) return <Spinner />
  if (pickQuery.isError) return <ErrorNote error={pickQuery.error} />
  if (!pick) return null // isError above covers "not found"/"not a member"; this never renders

  const myPage = progress.data?.find((p) => p.user.id === session.userId)?.current_page ?? 0
  const total = pick.book.total_pages

  return (
    <>
      <PageHeading title="Discussion">
        <p className="text-ink-600">
          <span className="font-serif font-semibold text-ink-900">{pick.book.title}</span> · you’re on page {myPage}
          {total !== null && ` of ${total}`}
        </p>
      </PageHeading>

      <p className="mb-2 text-sm">
        <Link
          to="/discussion"
          className="font-semibold text-ink-600 underline underline-offset-2 transition-colors duration-200 hover:text-ink-800"
        >
          ← All discussions
        </Link>
      </p>

      <p className="mb-5 rounded-lg bg-brass-50 px-4 py-3 text-sm text-brass-900">
        Comments marked as spoilers stay hidden until you’ve read as far as the person who wrote them.{' '}
        <Link to="/" className="font-semibold underline underline-offset-2">
          Update your progress
        </Link>{' '}
        to unlock more.
      </p>

      <div className="space-y-4">
        {comments.isPending && <Spinner label="Loading comments…" />}
        {comments.isError && <ErrorNote error={comments.error} />}
        {comments.data?.length === 0 && (
          <EmptyState title="It’s quiet in here">Be the first to say something about the book.</EmptyState>
        )}
        {comments.data?.map((c) =>
          c.is_gated ? (
            <GatedComment key={c.id} comment={c} myPage={myPage} />
          ) : (
            <CommentCard key={c.id} comment={c} pickId={pick.id} />
          ),
        )}
      </div>

      <CommentBox pickId={pick.id} myPage={myPage} />
    </>
  )
}

function CommentShell({
  comment,
  headerExtra,
  children,
}: {
  comment: Comment
  headerExtra?: ReactNode
  children: ReactNode
}) {
  return (
    <article className={cardClass}>
      <header className="mb-2 flex flex-wrap items-center gap-x-3 gap-y-1">
        <Avatar user={comment.user} size="sm" />
        <span className="font-semibold">{comment.user.name}</span>
        <time dateTime={comment.created_at} className="text-xs text-ink-600">
          {formatDateTime(comment.created_at)}
        </time>
        {comment.spoiler_flag && (
          <span className="rounded-full bg-red-100 px-2 py-0.5 text-xs font-medium text-red-800">
            Spoiler · from page {comment.author_page_at_post}
          </span>
        )}
        {headerExtra && <span className="ml-auto">{headerExtra}</span>}
      </header>
      {children}
    </article>
  )
}

function CommentCard({ comment, pickId }: { comment: Comment; pickId: number }) {
  const session = useRequiredSession()
  const del = useDeleteComment(pickId)
  const isMine = comment.user.id === session.userId

  function onDelete() {
    if (window.confirm('Delete this comment? This can’t be undone.')) {
      del.mutate(comment.id)
    }
  }

  return (
    <CommentShell
      comment={comment}
      headerExtra={
        isMine ? (
          <button
            type="button"
            onClick={onDelete}
            disabled={del.isPending}
            className="text-xs font-medium text-ink-500 transition-colors duration-200 hover:text-red-700 disabled:opacity-50"
          >
            {del.isPending ? 'Deleting…' : 'Delete'}
          </button>
        ) : undefined
      }
    >
      <p className="whitespace-pre-wrap break-words">{comment.content}</p>
      {del.isError && (
        <div className="mt-2">
          <ErrorNote error={del.error} />
        </div>
      )}
    </CommentShell>
  )
}

// Stand-in text to blur. The real text is never sent to the browser for a gated
// comment (the server returns content: null), so there is nothing to "inspect element" out of.
const PLACEHOLDER =
  'This comment talks about something that happens later in the book, so it has been hidden until you get there.'

/** A spoiler comment the reader hasn't caught up to: blurred, with "Reveal anyway". */
function GatedComment({ comment, myPage }: { comment: Comment; myPage: number }) {
  // Revealing is deliberate and explicit, so it's a separate request for the real text.
  const reveal = useMutation({ mutationFn: () => revealComment(comment.id) })

  if (reveal.data?.content) {
    return (
      <CommentShell comment={comment}>
        <p className="whitespace-pre-wrap break-words">{reveal.data.content}</p>
      </CommentShell>
    )
  }

  return (
    <CommentShell comment={comment}>
      {/* min-h gives the overlay (message + button) room even when the placeholder
          text only wraps to a line or two on a wide screen. */}
      <div className="relative min-h-28 overflow-hidden rounded-lg bg-ink-100">
        <p aria-hidden="true" className="select-none px-4 py-3 blur-sm">
          {PLACEHOLDER} {PLACEHOLDER}
        </p>
        <div className="absolute inset-0 flex flex-col items-center justify-center gap-2 bg-ink-100/60 px-4 text-center">
          <p className="text-sm font-medium text-ink-800">
            Spoiler hidden: written at page {comment.author_page_at_post}, and you’re on page {myPage}.
          </p>
          <button type="button" onClick={() => reveal.mutate()} disabled={reveal.isPending} className={`${btnSecondary} !py-1`}>
            {reveal.isPending ? 'Revealing…' : 'Reveal anyway'}
          </button>
        </div>
      </div>
      {reveal.isError && (
        <div className="mt-2">
          <ErrorNote error={reveal.error} />
        </div>
      )}
    </CommentShell>
  )
}

function CommentBox({ pickId, myPage }: { pickId: number; myPage: number }) {
  const post = usePostComment(pickId)
  const [content, setContent] = useState('')
  const [spoiler, setSpoiler] = useState(false)

  function onSubmit(e: FormEvent) {
    e.preventDefault()
    if (!content.trim()) return
    post.mutate(
      { content, spoiler_flag: spoiler },
      {
        onSuccess: () => {
          setContent('')
          setSpoiler(false)
        },
      },
    )
  }

  return (
    <form onSubmit={onSubmit} className={`${cardClass} mt-6 space-y-3`}>
      <label htmlFor="comment" className="block font-serif text-lg font-semibold">
        Add a comment
      </label>
      <textarea
        id="comment"
        rows={3}
        maxLength={5000}
        value={content}
        onChange={(e) => setContent(e.target.value)}
        placeholder="What are you thinking about the book?"
        className={inputClass}
      />
      <div>
        <label className="flex items-start gap-2 text-sm">
          <input
            type="checkbox"
            checked={spoiler}
            onChange={(e) => setSpoiler(e.target.checked)}
            className="mt-0.5 h-4 w-4 accent-burgundy-700"
          />
          <span>
            <span className="font-medium">Contains spoilers</span>
            <span className="text-ink-600">
              {' '}
              (hidden from anyone who hasn’t reached page {myPage} yet)
            </span>
          </span>
        </label>
        {spoiler && myPage === 0 && (
          // The gate compares against the author's page when they post, and page 0
          // hides nothing, so a spoiler flag without logged progress would be a no-op.
          <p role="note" className="mt-2 rounded-md bg-brass-50 px-3 py-2 text-xs text-brass-900">
            You haven’t logged any progress yet, so this won’t be hidden from anyone.{' '}
            <Link to="/" className="font-semibold underline underline-offset-2">
              Update your page first
            </Link>{' '}
            so the spoiler warning works.
          </p>
        )}
      </div>
      {post.isError && <ErrorNote error={post.error} />}
      <button type="submit" disabled={post.isPending || !content.trim()} className={btnPrimary}>
        {post.isPending ? 'Posting…' : 'Post comment'}
      </button>
    </form>
  )
}
