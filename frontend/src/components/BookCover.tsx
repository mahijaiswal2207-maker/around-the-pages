import { useState } from 'react'
import type { Book } from '../api/types'

/** Book cover with a typographic fallback for missing or broken images. */
export function BookCover({ book, className = '' }: { book: Pick<Book, 'title' | 'cover_url'>; className?: string }) {
  const [failed, setFailed] = useState(false)
  if (book.cover_url && !failed) {
    return (
      <img
        src={book.cover_url}
        alt={`Cover of ${book.title}`}
        loading="lazy"
        onError={() => setFailed(true)}
        className={`aspect-[2/3] rounded-md object-cover shadow-md ${className}`}
      />
    )
  }
  return (
    <div
      role="img"
      aria-label={`No cover available for ${book.title}`}
      className={`flex aspect-[2/3] items-center justify-center rounded-md bg-amber-100 p-3 text-center font-serif text-sm font-semibold text-amber-900 shadow-md ${className}`}
    >
      {book.title}
    </div>
  )
}
