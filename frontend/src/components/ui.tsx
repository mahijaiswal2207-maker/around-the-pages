import type { ReactNode } from 'react'
import { ApiError } from '../api/client'
import { Ornament } from './Ornament'

export function Spinner({ label = 'Loading…' }: { label?: string }) {
  return (
    <div role="status" className="flex items-center justify-center gap-3 py-16 text-ink-600">
      <span className="h-5 w-5 animate-spin rounded-full border-2 border-brass-200 border-t-burgundy-700" />
      {label}
    </div>
  )
}

export function ErrorNote({ error }: { error: unknown }) {
  const message = error instanceof ApiError || error instanceof Error ? error.message : 'Something went wrong.'
  // Errors deliberately stay in the conventional red family rather than the decorative
  // palette: a warning should read as a warning at a glance, not blend in as "just
  // another brass-toned note".
  return (
    <div role="alert" className="rounded-lg border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-800">
      {message}
    </div>
  )
}

export function EmptyState({ title, children }: { title: string; children?: ReactNode }) {
  return (
    <div className="appear rounded-2xl border border-dashed border-brass-300 bg-parchment-card/60 px-6 py-14 text-center">
      <h2 className="font-serif text-xl font-semibold text-ink-900">{title}</h2>
      {children && <div className="mx-auto mt-2 max-w-md text-ink-600">{children}</div>}
    </div>
  )
}

export function PageHeading({ title, children }: { title: string; children?: ReactNode }) {
  return (
    <div className="mb-6 flex flex-wrap items-end justify-between gap-3">
      <div>
        <h1 className="font-serif text-3xl font-semibold tracking-tight text-ink-900">{title}</h1>
        <Ornament className="mt-2" />
      </div>
      {children}
    </div>
  )
}
