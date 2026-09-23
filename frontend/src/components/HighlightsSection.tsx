import { useState, type ChangeEvent, type FormEvent } from 'react'
import { useAddHighlight, useDeleteHighlight, useHighlights } from '../api/hooks'
import type { Highlight } from '../api/types'
import { formatDate } from '../format'
import { useRequiredSession } from '../useSession'
import { btnPrimary, btnSecondary, cardClass, cardLift, inputClass } from '../styles'
import { Avatar } from './Avatar'
import { EmptyState, ErrorNote, Spinner } from './ui'

const MAX_FILE_BYTES = 10 * 1024 * 1024 // 10 MB, checked before ever attempting an upload

/**
 * A pick's highlights gallery: everyone's photos of quotes/passages they liked.
 * Used on both Dashboard (the current pick, `canAdd`) and History (each past
 * pick, read-only) - one component, so the two pages can't drift apart, the same
 * reasoning as CandidateRow/BookCover/ProgressBar elsewhere in this app.
 */
export function HighlightsSection({ pickId, canAdd }: { pickId: number; canAdd: boolean }) {
  const highlights = useHighlights(pickId)
  const [showForm, setShowForm] = useState(false)

  return (
    <section aria-labelledby={`highlights-heading-${pickId}`}>
      <div className="mb-3 flex flex-wrap items-center justify-between gap-3">
        <h2 id={`highlights-heading-${pickId}`} className="font-serif text-xl font-semibold">
          Highlights
        </h2>
        {canAdd && (
          <button type="button" onClick={() => setShowForm((s) => !s)} className={btnSecondary}>
            {showForm ? 'Cancel' : 'Add highlight'}
          </button>
        )}
      </div>

      {canAdd && showForm && <AddHighlightForm pickId={pickId} onPosted={() => setShowForm(false)} />}

      {highlights.isPending && <Spinner label="Loading highlights…" />}
      {highlights.isError && <ErrorNote error={highlights.error} />}
      {highlights.data?.length === 0 && (
        <EmptyState title="No highlights yet">
          {canAdd
            ? 'Snap a photo of a quote or passage you liked and share it here.'
            : 'Nobody shared a highlight for this book.'}
        </EmptyState>
      )}
      {highlights.data && highlights.data.length > 0 && (
        // items-start: these are user photos at their own natural aspect ratio (no
        // cropping), so cards are naturally different heights - unlike the member
        // progress grid, they should NOT stretch to match the tallest one in a row.
        <div className="grid grid-cols-[repeat(auto-fit,minmax(12rem,1fr))] items-start gap-4">
          {highlights.data.map((h) => (
            <HighlightCard key={h.id} highlight={h} canDelete={canAdd} />
          ))}
        </div>
      )}
    </section>
  )
}

function HighlightCard({ highlight, canDelete }: { highlight: Highlight; canDelete: boolean }) {
  const session = useRequiredSession()
  const del = useDeleteHighlight(highlight.pick_id)
  const isMine = highlight.user.id === session.userId

  function onDelete() {
    if (window.confirm('Delete this highlight? This can’t be undone.')) {
      del.mutate(highlight.id)
    }
  }

  return (
    <figure className={`${cardClass} ${cardLift} !p-3`}>
      <img
        src={highlight.image_url}
        alt={highlight.caption ? `Highlight: ${highlight.caption}` : `A highlight shared by ${highlight.user.name}`}
        loading="lazy"
        // highlight-photo: a plain soft-shadow "photo" treatment, not .book-cover's
        // spine/page-edge effect - that one implies fixed book-cover proportions,
        // which a photo of a page or quote, at whatever aspect ratio it was taken,
        // isn't. No forced crop or fixed aspect ratio either: displayed as-is.
        className="highlight-photo w-full rounded-md"
      />
      <figcaption className="mt-3">
        <div className="flex items-center gap-2">
          <Avatar user={highlight.user} size="sm" />
          <span className="truncate text-sm font-semibold text-ink-900">{highlight.user.name}</span>
          {highlight.page_number !== null && (
            <span className="ml-auto shrink-0 text-xs text-ink-600">p. {highlight.page_number}</span>
          )}
        </div>
        {highlight.caption && (
          <p className="mt-1.5 whitespace-pre-wrap break-words text-sm text-ink-700">{highlight.caption}</p>
        )}
        <div className="mt-1.5 flex items-center justify-between gap-2">
          <time dateTime={highlight.created_at} className="text-xs text-ink-500">
            {formatDate(highlight.created_at)}
          </time>
          {canDelete && isMine && (
            <button
              type="button"
              onClick={onDelete}
              disabled={del.isPending}
              className="text-xs font-medium text-burgundy-800 transition-colors duration-200 hover:text-burgundy-900 disabled:opacity-50"
            >
              {del.isPending ? 'Deleting…' : 'Delete'}
            </button>
          )}
        </div>
        {del.isError && (
          <div className="mt-1.5">
            <ErrorNote error={del.error} />
          </div>
        )}
      </figcaption>
    </figure>
  )
}

function AddHighlightForm({ pickId, onPosted }: { pickId: number; onPosted: () => void }) {
  const add = useAddHighlight(pickId)
  const [file, setFile] = useState<File | null>(null)
  const [fileError, setFileError] = useState<string | null>(null)
  const [caption, setCaption] = useState('')
  const [pageNumber, setPageNumber] = useState('')

  function onFileChange(e: ChangeEvent<HTMLInputElement>) {
    add.reset()
    const selected = e.target.files?.[0] ?? null
    if (selected && selected.size > MAX_FILE_BYTES) {
      // Rejected before ever touching the network - no signature request, no
      // upload attempt - so an oversized photo fails instantly, not after a
      // slow upload that Cloudinary would likely reject anyway.
      setFile(null)
      setFileError(`That photo is ${(selected.size / (1024 * 1024)).toFixed(1)} MB - please choose one under 10 MB.`)
      e.target.value = ''
      return
    }
    setFileError(null)
    setFile(selected)
  }

  const pageNum = pageNumber.trim() === '' ? null : Number(pageNumber)
  const pageValid = pageNum === null || (Number.isInteger(pageNum) && pageNum > 0)

  function onSubmit(e: FormEvent) {
    e.preventDefault()
    if (!file || !pageValid) return
    add.mutate(
      { file, caption, pageNumber: pageNum },
      {
        onSuccess: () => {
          setFile(null)
          setCaption('')
          setPageNumber('')
          onPosted()
        },
      },
    )
  }

  return (
    <form onSubmit={onSubmit} className={`${cardClass} mb-4 space-y-3`}>
      <div>
        <label htmlFor="highlight-file" className="mb-1 block text-sm font-medium">
          Photo
        </label>
        <input
          id="highlight-file"
          type="file"
          accept="image/*"
          onChange={onFileChange}
          className={`${inputClass} file:mr-3 file:rounded-md file:border-0 file:bg-brass-100 file:px-3 file:py-1.5 file:text-sm file:font-medium file:text-brass-900`}
        />
        {fileError && (
          <p role="alert" className="mt-1 text-xs text-red-700">
            {fileError}
          </p>
        )}
      </div>
      <div>
        <label htmlFor="highlight-caption" className="mb-1 block text-sm font-medium">
          Caption <span className="font-normal text-ink-600">(optional)</span>
        </label>
        <textarea
          id="highlight-caption"
          rows={2}
          maxLength={2000}
          value={caption}
          onChange={(e) => {
            add.reset()
            setCaption(e.target.value)
          }}
          placeholder="What made this one worth sharing?"
          className={inputClass}
        />
      </div>
      <div className="max-w-40">
        <label htmlFor="highlight-page" className="mb-1 block text-sm font-medium">
          Page <span className="font-normal text-ink-600">(optional)</span>
        </label>
        <input
          id="highlight-page"
          type="number"
          min={1}
          inputMode="numeric"
          value={pageNumber}
          onChange={(e) => {
            add.reset()
            setPageNumber(e.target.value)
          }}
          className={inputClass}
        />
        {!pageValid && (
          <p role="alert" className="mt-1 text-xs text-red-700">
            Enter a positive page number, or leave it blank.
          </p>
        )}
      </div>

      {add.isError && <ErrorNote error={add.error} />}

      <button type="submit" disabled={!file || !pageValid || add.isPending} className={btnPrimary}>
        {add.isPending ? 'Uploading…' : 'Post highlight'}
      </button>
    </form>
  )
}
