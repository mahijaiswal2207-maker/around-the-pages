import { queryOptions, useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { api } from './client'
import type {
  Book,
  BookCandidate,
  Comment,
  MemberProgress,
  Nomination,
  BookPick,
  PickStatus,
  ProgressUpdate,
} from './types'

// ---------------------------------------------------------------------------
// Queries. Query keys are hierarchical (['picks', groupId, status]) so a mutation
// can invalidate a whole family at once, e.g. everything under ['picks'].
// ---------------------------------------------------------------------------

const picksQuery = (groupId: number, status: PickStatus) =>
  queryOptions({
    queryKey: ['picks', groupId, status],
    queryFn: () => api<BookPick[]>(`/groups/${groupId}/picks`, { query: { status } }),
  })

/** The group's current book, or null if they aren't reading anything right now. */
export function useCurrentPick(groupId: number) {
  return useQuery({
    ...picksQuery(groupId, 'current'),
    // The backend guarantees at most one current pick per group.
    select: (picks) => picks[0] ?? null,
  })
}

export function usePastPicks(groupId: number) {
  return useQuery(picksQuery(groupId, 'past'))
}

/** Exported as options (not a hook) so History can run one per pick via useQueries. */
export const progressQuery = (pickId: number) =>
  queryOptions({
    queryKey: ['progress', pickId],
    queryFn: () => api<MemberProgress[]>(`/picks/${pickId}/progress`),
  })

export function usePickProgress(pickId: number | undefined) {
  return useQuery({
    ...progressQuery(pickId ?? 0),
    enabled: pickId !== undefined,
  })
}

export function useComments(pickId: number | undefined) {
  return useQuery({
    queryKey: ['comments', pickId],
    queryFn: () => api<Comment[]>(`/picks/${pickId}/comments`),
    enabled: pickId !== undefined,
    // Cheap "live-ish" thread without websockets: pick up friends' new comments.
    refetchInterval: 20_000,
  })
}

export function useNominations(groupId: number) {
  return useQuery({
    queryKey: ['nominations', groupId],
    queryFn: () => api<Nomination[]>(`/groups/${groupId}/nominations`),
  })
}

/**
 * Open Library search. Only runs once a term has been submitted (`term` is null until
 * then). retry is off because the upstream is slow: retrying a timeout would make
 * the user wait several times longer just to see the same error.
 */
export function useBookSearch(term: string | null) {
  return useQuery({
    queryKey: ['book-search', term],
    queryFn: () => api<BookCandidate[]>('/books/search', { query: { q: term ?? '' } }),
    enabled: term !== null && term.length >= 2,
    staleTime: 5 * 60_000,
    retry: false,
  })
}

// ---------------------------------------------------------------------------
// Mutations
// ---------------------------------------------------------------------------

export function useUpdateProgress(pickId: number) {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (update: ProgressUpdate) =>
      api<MemberProgress>(`/picks/${pickId}/progress`, { method: 'PUT', body: update }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['progress', pickId] })
      // Moving to a later page can un-gate spoilers, so the thread must be re-fetched.
      qc.invalidateQueries({ queryKey: ['comments', pickId] })
    },
  })
}

export function usePostComment(pickId: number) {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (input: { content: string; spoiler_flag: boolean }) =>
      api<Comment>(`/picks/${pickId}/comments`, { method: 'POST', body: input }),
    // Returning the promise keeps the mutation "pending" until the thread has refetched,
    // so the form clears at the same moment the new comment appears in the list.
    onSuccess: () => qc.invalidateQueries({ queryKey: ['comments', pickId] }),
  })
}

/** Fetch one comment's real text, bypassing spoiler gating ("reveal anyway"). */
export function revealComment(commentId: number) {
  return api<Comment>(`/comments/${commentId}`)
}

export function useFinishPick() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (pickId: number) => api<BookPick>(`/picks/${pickId}`, { method: 'PATCH', body: { status: 'past' } }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['picks'] }),
  })
}

export function useVote(groupId: number) {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: ({ nominationId, vote }: { nominationId: number; vote: boolean }) =>
      api<Nomination>(`/nominations/${nominationId}/vote`, { method: vote ? 'PUT' : 'DELETE' }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['nominations', groupId] }),
  })
}

/**
 * Nominating from a search result is two calls: save the book (idempotent on its Open
 * Library id, so it may already exist), then put it on the ballot.
 */
export function useNominate(groupId: number) {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: async (candidate: BookCandidate) => {
      const book = await api<Book>('/books', { method: 'POST', body: candidate })
      return api<Nomination>(`/groups/${groupId}/nominations`, {
        method: 'POST',
        body: { book_id: book.id },
      })
    },
    onSuccess: () => qc.invalidateQueries({ queryKey: ['nominations', groupId] }),
  })
}

export function usePromoteNomination() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (nominationId: number) => api<BookPick>(`/nominations/${nominationId}/promote`, { method: 'POST' }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['picks'] })
      qc.invalidateQueries({ queryKey: ['nominations'] })
    },
  })
}
