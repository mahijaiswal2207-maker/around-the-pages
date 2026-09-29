import { queryOptions, useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useActiveGroupContext } from '../useActiveGroup'
import { uploadToCloudinary } from './cloudinary'
import { api } from './client'
import type {
  AuthConfig,
  Book,
  BookCandidate,
  Comment,
  Group,
  Highlight,
  Me,
  Member,
  MemberProgress,
  Nomination,
  BookPick,
  PickStatus,
  ProgressUpdate,
  RegisterResult,
  SecurityQuestionLookup,
  UploadSignature,
} from './types'

// ---------------------------------------------------------------------------
// Auth. See backend/app/routers/auth.py for the routes these call, and
// AuthProvider.tsx for how useMe's result becomes "am I signed in" app-wide.
// ---------------------------------------------------------------------------

/** The signed-in caller's own account, from the auth cookie - null (an error
 * state, not a value) when there isn't one. retry: false because a 401 here
 * just means "not signed in", which is an expected, common state, not
 * something worth retrying like a flaky network blip. */
export function useMe() {
  return useQuery({
    queryKey: ['auth', 'me'],
    queryFn: () => api<Me>('/auth/me'),
    retry: false,
  })
}

/** How this server is set up (whether email features are on), from GET /auth/config.
 * Public, so it works signed out - the sign-up/login pages need it. Cached for a
 * few minutes rather than refetched on every focus: it only changes when the
 * server's own settings do. */
export function useAuthConfig() {
  return useQuery({
    queryKey: ['auth', 'config'],
    queryFn: () => api<AuthConfig>('/auth/config'),
    staleTime: 5 * 60_000,
  })
}

export function useRegister() {
  return useMutation({
    mutationFn: (input: {
      email: string
      password: string
      name: string
      security_question: string
      security_answer: string
    }) => api<RegisterResult>('/auth/register', { method: 'POST', body: input }),
  })
}

export function useVerifyEmail() {
  return useMutation({
    mutationFn: (token: string) => api<{ message: string }>('/auth/verify-email', { method: 'POST', body: { token } }),
  })
}

export function useResendVerification() {
  return useMutation({
    mutationFn: (email: string) =>
      api<{ message: string }>('/auth/resend-verification', { method: 'POST', body: { email } }),
  })
}

export function useLogin() {
  const qc = useQueryClient()
  const { clearGroup } = useActiveGroupContext()
  return useMutation({
    mutationFn: (input: { email: string; password: string }) =>
      api<Me>('/auth/login', { method: 'POST', body: input }),
    onSuccess: (me) => {
      // Seed the cache directly from the response rather than waiting on a
      // refetch: the cookie is already set by the time this resolves, so the
      // next GET /auth/me would return the same thing anyway - this just skips
      // the round trip, so AuthProvider sees "signed in" the instant login succeeds.
      qc.setQueryData(['auth', 'me'], me)
      // Always clear whatever club was active before (React state included,
      // not just localStorage - see useActiveGroup.ts's clearGroup), even
      // though logout already does this too: a shared browser can go
      // straight from one account's session simply expiring (no explicit
      // logout) to a *different* account logging in, and that second account
      // has no business inheriting the first one's active club. RequireGroup
      // sends them to the picker instead, which auto-selects instantly if
      // they themselves have exactly one club (see JoinClub.tsx) - costing a
      // returning solo-club user nothing in practice.
      clearGroup()
    },
  })
}

export function useLogout() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: () => api<{ message: string }>('/auth/logout', { method: 'POST' }),
    onSuccess: () => qc.setQueryData(['auth', 'me'], null),
  })
}

export function useForgotPassword() {
  return useMutation({
    mutationFn: (email: string) =>
      api<{ message: string }>('/auth/forgot-password', { method: 'POST', body: { email } }),
  })
}

export function useResetPassword() {
  return useMutation({
    mutationFn: (input: { token: string; new_password: string }) =>
      api<{ message: string }>('/auth/reset-password', { method: 'POST', body: input }),
  })
}

// --- Security-question recovery: independent of email features entirely (see
// backend/app/routers/auth.py's module docstring) - no useAuthConfig gate needed
// around either of these two. ---

/** Step 1: email in, that account's security question out (or a specific error -
 * unknown account, or one that predates this feature - see ForgotPassword.tsx for
 * how those two are told apart in the UI). */
export function useForgotPasswordLookup() {
  return useMutation({
    mutationFn: (email: string) =>
      api<SecurityQuestionLookup>('/auth/forgot-password/lookup', { method: 'POST', body: { email } }),
  })
}

/** Step 2: prove you know the answer, set a new password. */
export function useForgotPasswordReset() {
  return useMutation({
    mutationFn: (input: { email: string; security_answer: string; new_password: string }) =>
      api<{ message: string }>('/auth/forgot-password/reset', { method: 'POST', body: input }),
  })
}

// ---------------------------------------------------------------------------
// Queries. Query keys are hierarchical (['picks', groupId, status]) so a mutation
// can invalidate a whole family at once, e.g. everything under ['picks'].
// ---------------------------------------------------------------------------

const picksQuery = (groupId: number, status: PickStatus) =>
  queryOptions({
    queryKey: ['picks', groupId, status],
    queryFn: () => api<BookPick[]>(`/groups/${groupId}/picks`, { query: { status } }),
  })

/** Every book the group is currently reading - could be none, one, or several;
 * there's no "one current pick" rule on the backend, so this is never narrowed
 * to a single result. Most-recently-started first (the backend's own order). */
export function useCurrentPicks(groupId: number) {
  return useQuery(picksQuery(groupId, 'current'))
}

export function usePastPicks(groupId: number) {
  return useQuery(picksQuery(groupId, 'past'))
}

/** One pick by id, whatever its status. Used by the pick-scoped Discussion route
 * (/discussion/:pickId) to show the book's title even though - now that a group
 * can have several current picks - there's no single "the current pick" to look
 * it up from anymore. */
export function usePick(pickId: number) {
  return useQuery({
    queryKey: ['pick', pickId],
    queryFn: () => api<BookPick>(`/picks/${pickId}`),
  })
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

/** The group's roster, in join order. Used by both the Dashboard/History layouts
 * (which need to know how many members to lay out for) and the Settings page. */
export function useMembers(groupId: number) {
  return useQuery({
    queryKey: ['members', groupId],
    queryFn: () => api<Member[]>(`/groups/${groupId}/members`),
  })
}

/** Every club the signed-in caller belongs to - what JoinClub.tsx uses to
 * decide whether to auto-select a solo club, offer a switcher, or show the
 * "join/create a club" empty state, and what Settings.tsx lists to switch
 * between clubs from. */
export function useMyGroups() {
  return useQuery({
    queryKey: ['groups', 'mine'],
    queryFn: () => api<Group[]>('/groups/mine'),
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

/**
 * Open Library's "trending today" list - what the nominate section shows before
 * anyone has typed a search, so that section is never empty. Same BookCandidate
 * shape as useBookSearch, so both render through the same list/card. Always
 * enabled (unlike search, which waits for a term): it's meant to be there
 * immediately. A long staleTime and no retry for the same reason as search - it's
 * "today's trending books", not something that needs refetching often, and this
 * upstream can be slow, so retrying a timeout would only make the wait longer.
 */
export function useTrendingBooks() {
  return useQuery({
    queryKey: ['trending-books'],
    queryFn: () => api<BookCandidate[]>('/books/trending'),
    staleTime: 60 * 60_000,
    retry: false,
  })
}

// ---------------------------------------------------------------------------
// Mutations
// ---------------------------------------------------------------------------

/** Fill in a book's page count after the fact (e.g. it was nominated without one -
 * see Vote.tsx's needsPages). Only works while total_pages is still null; the
 * backend 409s otherwise (see books.py's update_book), which the "Add page count"
 * form surfaces via its normal error state, same as any other mutation here. */
export function useUpdateBook() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: ({ bookId, totalPages }: { bookId: number; totalPages: number }) =>
      api<Book>(`/books/${bookId}`, { method: 'PATCH', body: { total_pages: totalPages } }),
    // The book is embedded in every pick/nomination response, not fetched on its
    // own, so refetching those lists is what gets the new total_pages to every
    // member's screen - same "invalidate the lists that embed it" approach
    // useUpdateProgress's `finished` branch and usePromoteNomination already use.
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['picks'] })
      qc.invalidateQueries({ queryKey: ['nominations'] })
    },
  })
}

export function useUpdateProgress(pickId: number) {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (update: ProgressUpdate) =>
      api<MemberProgress>(`/picks/${pickId}/progress`, { method: 'PUT', body: update }),
    onSuccess: (_data, variables) => {
      qc.invalidateQueries({ queryKey: ['progress', pickId] })
      // Moving to a later page can un-gate spoilers, so the thread must be re-fetched.
      qc.invalidateQueries({ queryKey: ['comments', pickId] })
      // Setting `finished` might have just completed this pick (every member
      // finished -> the backend moves it current -> past on its own). Refetch
      // every picks list, not just this group's - simplest way to catch that
      // without threading a groupId through this hook too.
      if (variables.finished !== undefined) {
        qc.invalidateQueries({ queryKey: ['picks'] })
      }
    },
  })
}

/** Delete *my own* progress on this pick - resets my card back to "hasn't started
 * yet" without touching anyone else's. Scoped server-side to the caller's own row
 * (see progress.py's delete_my_progress); there's no id in the URL to get wrong. */
export function useDeleteMyProgress(pickId: number) {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: () => api<null>(`/picks/${pickId}/progress/me`, { method: 'DELETE' }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['progress', pickId] })
      // Could have just deleted a finished=true row, which changes "X of Y
      // finished" - same picks-list refetch useUpdateProgress does for that.
      qc.invalidateQueries({ queryKey: ['picks'] })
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

/** Delete a comment. The backend restricts this to the comment's own author (see
 * comments.py's delete_comment) - the frontend only ever shows the option on the
 * viewer's own comments in the first place (see Discussion.tsx), but the real
 * enforcement is server-side either way. */
export function useDeleteComment(pickId: number) {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (commentId: number) => api<null>(`/comments/${commentId}`, { method: 'DELETE' }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['comments', pickId] }),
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

/** Start a brand-new club. The caller (from the auth cookie) is added as its
 * first member in the same request - see routers/groups.py's create_group -
 * so there's no separate "now join it" step the way there used to be. */
export function useCreateGroup() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (name: string) => api<Group>('/groups', { method: 'POST', body: { name } }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['groups', 'mine'] }),
  })
}

/** Look up a club by invite code, to show "Join <name>?" before committing -
 * a query, not a mutation: it doesn't change anything (see GET
 * /groups/{invite_code} in routers/groups.py), just reads. */
export function useGroupByInviteCode(inviteCode: string | null) {
  return useQuery({
    queryKey: ['group-by-code', inviteCode],
    queryFn: () => api<Group>(`/groups/${encodeURIComponent(inviteCode ?? '')}`),
    enabled: inviteCode !== null && inviteCode.trim() !== '',
    retry: false,
  })
}

/** Join a club by invite code, linking the signed-in caller's real account to
 * it. Idempotent on the backend (see join_group) - calling this on a club
 * already joined is harmless, not an error. */
export function useJoinGroupByCode() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (inviteCode: string) => api<Group>(`/groups/${encodeURIComponent(inviteCode)}/join`, { method: 'POST' }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['groups', 'mine'] }),
  })
}

/**
 * Permanently delete a whole pick (nominated, current, or past) and everything
 * tied to it - progress, comments, highlights. Any member may call this (see
 * picks.py's delete_pick); the frontend's job is the confirmation step, not an
 * ownership check the backend doesn't have either. Invalidates broadly since a
 * pick can disappear from more than one list depending on its status.
 */
export function useDeletePick() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (pickId: number) => api<null>(`/picks/${pickId}`, { method: 'DELETE' }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['picks'] }),
  })
}

/** Withdraw a nomination from the ballot outright (not just your own vote). Any
 * member may do this (see nominations.py's delete_nomination). */
export function useDeleteNomination(groupId: number) {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (nominationId: number) => api<null>(`/nominations/${nominationId}`, { method: 'DELETE' }),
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

/** A pick's highlights gallery, most recent first (the backend already sorts them). */
export function useHighlights(pickId: number) {
  return useQuery({
    queryKey: ['highlights', pickId],
    queryFn: () => api<Highlight[]>(`/picks/${pickId}/highlights`),
  })
}

interface AddHighlightInput {
  file: File
  caption: string
  pageNumber: number | null
}

/**
 * The full "post a highlight" flow, as one mutation with one pending/error state
 * (the same shape as every other mutation here), even though it's three requests
 * under the hood: get a signature from our backend, upload the file straight to
 * Cloudinary with it, then save the resulting URL as a Highlight. Mirrors
 * useNominate's two-step "create book, then create nomination" for the same
 * reason - the UI just calls .mutate() and doesn't need to know it's multi-step.
 */
export function useAddHighlight(pickId: number) {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: async ({ file, caption, pageNumber }: AddHighlightInput) => {
      const signature = await api<UploadSignature>('/uploads/signature', { method: 'POST' })
      const imageUrl = await uploadToCloudinary(file, signature)
      return api<Highlight>(`/picks/${pickId}/highlights`, {
        method: 'POST',
        body: { image_url: imageUrl, caption: caption.trim() || null, page_number: pageNumber },
      })
    },
    onSuccess: () => qc.invalidateQueries({ queryKey: ['highlights', pickId] }),
  })
}

export function useDeleteHighlight(pickId: number) {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (highlightId: number) => api<null>(`/highlights/${highlightId}`, { method: 'DELETE' }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['highlights', pickId] }),
  })
}
