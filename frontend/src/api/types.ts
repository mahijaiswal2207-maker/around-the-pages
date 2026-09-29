// Shapes of the backend's JSON responses. These mirror the Pydantic schemas in
// backend/app/schemas/ by hand; if a schema changes, change it here too.

export interface User {
  id: number
  name: string
  avatar_url: string | null
}

export interface Group {
  id: number
  name: string
  invite_code: string
}

/** The signed-in caller's own account - what GET /auth/me returns. Distinct from
 * User (above): email/email_verified are private account details, not something
 * other club members see about each other (their User only ever has
 * id/name/avatar_url - see backend/app/schemas/common.py's UserOut). */
export interface Me {
  id: number
  email: string
  name: string
  avatar_url: string | null
  email_verified: boolean
  created_at: string
}

/** GET /auth/config - how the server is set up, read instead of hardcoded. */
export interface AuthConfig {
  /** EMAIL_FEATURES_ENABLED on the backend. Off: no email verification, no emailed
   * password reset - see backend/app/routers/auth.py. The security-question reset
   * flow doesn't depend on this at all; it works either way. */
  email_features_enabled: boolean
  /** The exact, ordered list of security questions the register page's dropdown
   * should offer - whatever isn't one of these, POST /auth/register will reject. */
  security_questions: string[]
}

export interface SecurityQuestionLookup {
  security_question: string
}

export interface RegisterResult {
  email: string
  message: string
  /** True only with email features on: the account can't sign in until its emailed
   * link is clicked. False: it's already usable, so sign the person straight in. */
  verification_required: boolean
}

export interface Member {
  user: User
  joined_at: string
}

export interface Book {
  id: number
  title: string
  author: string
  cover_url: string | null
  // null when Open Library has no page count and nobody has supplied one.
  total_pages: number | null
  open_library_id: string | null
}

/** A search hit from Open Library. Not saved until the user nominates it. */
export interface BookCandidate {
  open_library_id: string
  title: string
  author: string
  cover_url: string | null
  total_pages: number | null
}

export type PickStatus = 'current' | 'past' | 'nominated'

export interface BookPick {
  id: number
  group_id: number
  status: PickStatus
  started_at: string | null
  finished_at: string | null
  book: Book
}

export interface MemberProgress {
  user: User
  current_page: number
  rating: number | null
  thoughts_note: string
  /** This member's own "I finished reading this" flag - independent of every
   * other member's. A pick moves to History once every current member's is true. */
  finished: boolean
  finished_at: string | null
  updated_at: string | null
}

export interface ProgressUpdate {
  current_page?: number
  rating?: number | null
  thoughts_note?: string
  finished?: boolean
}

export interface Comment {
  id: number
  pick_id: number
  user: User
  /** null while the comment is gated (the server withholds the text). */
  content: string | null
  created_at: string
  spoiler_flag: boolean
  author_page_at_post: number
  is_gated: boolean
}

export interface Nomination {
  id: number
  group_id: number
  book: Book
  nominated_by: number
  nominator: User
  vote_count: number
  has_voted: boolean
}

export interface Highlight {
  id: number
  pick_id: number
  user: User
  image_url: string
  caption: string | null
  page_number: number | null
  created_at: string
}

/** Everything needed to upload one file straight to Cloudinary - see api/cloudinary.ts. */
export interface UploadSignature {
  signature: string
  timestamp: number
  api_key: string
  cloud_name: string
  folder: string
}
