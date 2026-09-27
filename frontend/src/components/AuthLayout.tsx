import type { ReactNode } from 'react'
import { BookshelfBackdrop } from './BookshelfBackdrop'
import { CornerFlourish } from './CornerFlourish'

/**
 * Shared chrome for every signed-out page (register, log in, verify email,
 * forgot/reset password): the same centered-card-over-a-bookshelf look
 * Join.tsx established, now reused by five pages instead of duplicated across
 * them. `title`/`subtitle` are the page's own; `children` is its form.
 */
export function AuthLayout({ title, subtitle, children }: { title: string; subtitle: ReactNode; children: ReactNode }) {
  return (
    <div className="relative flex min-h-screen items-center justify-center overflow-hidden px-4 py-10">
      <BookshelfBackdrop className="pointer-events-none absolute inset-x-0 bottom-0 h-56 w-full opacity-40 sm:h-72" />

      <div className="relative w-full max-w-md">
        <div className="mb-8 text-center">
          <p className="text-4xl" aria-hidden="true">
            📚
          </p>
          <h1 className="mt-2 font-serif text-3xl font-semibold tracking-tight text-ink-900">Around the Pages</h1>
          <p className="mt-2 text-ink-600">{subtitle}</p>
        </div>

        <div className="relative rounded-2xl border border-brass-200 bg-parchment-card p-6 shadow-sm">
          <CornerFlourish className="absolute -left-1 -top-1 h-8 w-8" />
          <CornerFlourish flip className="absolute -right-1 -top-1 h-8 w-8" />
          <h2 className="mb-4 font-serif text-xl font-semibold text-ink-900">{title}</h2>
          {children}
        </div>
      </div>
    </div>
  )
}
