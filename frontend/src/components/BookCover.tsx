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
        // book-cover: a layered shadow plus faint spine/page-edge highlights, so a
        // cover reads as a small physical object rather than a flat rectangle.
        className={`book-cover aspect-[2/3] rounded-sm object-cover ${className}`}
      />
    )
  }
  return (
    <div
      role="img"
      aria-label={`No cover available for ${book.title}`}
      className={`book-cover flex aspect-[2/3] items-center justify-center rounded-sm bg-burgundy-100 p-3 text-center font-serif text-sm font-semibold text-burgundy-800 ${className}`}
    >
      {book.title}
    </div>
  )
}
