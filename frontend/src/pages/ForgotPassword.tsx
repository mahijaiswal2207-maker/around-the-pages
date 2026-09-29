import { useRef, useState, type FormEvent } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { ApiError } from '../api/client'
import { useAuthConfig, useForgotPasswordLookup, useForgotPasswordReset } from '../api/hooks'
import { AuthLayout } from '../components/AuthLayout'
import { ErrorNote } from '../components/ui'
import { btnPrimary, inputClass } from '../styles'

/**
 * Self-service password reset with no email involved: a security question set at
 * registration, answered from memory. Works whether EMAIL_FEATURES_ENABLED is on
 * or off (see backend/app/routers/auth.py) - this is the link Login.tsx always
 * shows, unconditionally, unlike the old emailed-link flow it sits alongside
 * (ForgotPasswordEmail.tsx, still reachable from here when email is on).
 *
 * Two steps, both on this one page/route rather than two URLs like the emailed
 * flow: step 1 (email) has to hand back the question before step 2 (answer + new
 * password) can be attempted at all, so there's no independently-useful URL for
 * step 2 the way an emailed link's ?token= is.
 */
export default function ForgotPassword() {
  const config = useAuthConfig()
  const navigate = useNavigate()
  const lookup = useForgotPasswordLookup()
  const reset = useForgotPasswordReset()

  const [email, setEmail] = useState('')
  const [question, setQuestion] = useState<string | null>(null)
  const [answer, setAnswer] = useState('')
  const [newPassword, setNewPassword] = useState('')
  const [confirm, setConfirm] = useState('')
  const [confirmDone, setConfirmDone] = useState(false)
  const confirmRef = useRef<HTMLInputElement>(null)

  // A pre-migration account (created before this feature existed) has no
  // question set - a distinct, expected case, not a mistake the way an unknown
  // email is, so it gets its own calmer explanation instead of sitting in the
  // same red error box (see the render below).
  const noQuestionSet = lookup.isError && lookup.error instanceof ApiError && lookup.error.status === 409

  function onLookupSubmit(e: FormEvent) {
    e.preventDefault()
    lookup.mutate(email, { onSuccess: (result) => setQuestion(result.security_question) })
  }

  function onResetSubmit(e: FormEvent) {
    e.preventDefault()
    if (confirm !== newPassword) {
      setConfirmDone(true)
      confirmRef.current?.focus()
      return
    }
    reset.mutate(
      { email, security_answer: answer, new_password: newPassword },
      { onSuccess: () => navigate('/login', { state: { notice: 'Password reset. You can sign in with it now.' } }) },
    )
  }

  const mismatch = confirmDone && confirm !== newPassword

  // Step 2: the question is back, so ask for the answer and a new password.
  if (question !== null) {
    return (
      <AuthLayout title="Answer your security question" subtitle="Almost there.">
        <p className="mb-4 text-sm font-medium text-ink-800">{question}</p>
        <form onSubmit={onResetSubmit} className="space-y-4">
          <div>
            <label htmlFor="answer" className="mb-1 block text-sm font-medium">
              Your answer
            </label>
            <input
              id="answer"
              value={answer}
              onChange={(e) => {
                reset.reset()
                setAnswer(e.target.value)
              }}
              required
              maxLength={200}
              autoComplete="off"
              className={inputClass}
            />
          </div>
          <div>
            <label htmlFor="new-password" className="mb-1 block text-sm font-medium">
              New password
            </label>
            <input
              id="new-password"
              type="password"
              value={newPassword}
              onChange={(e) => setNewPassword(e.target.value)}
              required
              minLength={8}
              maxLength={72}
              autoComplete="new-password"
              placeholder="At least 8 characters"
              className={inputClass}
            />
          </div>
          <div>
            <label htmlFor="confirm-password" className="mb-1 block text-sm font-medium">
              Confirm new password
            </label>
            <input
              id="confirm-password"
              ref={confirmRef}
              type="password"
              value={confirm}
              onChange={(e) => setConfirm(e.target.value)}
              onBlur={() => confirm !== '' && setConfirmDone(true)}
              required
              maxLength={72}
              autoComplete="new-password"
              placeholder="Type it again"
              aria-invalid={mismatch}
              aria-describedby={mismatch ? 'confirm-password-error' : undefined}
              className={`${inputClass} ${mismatch ? '!border-red-600' : ''}`}
            />
            {mismatch && (
              <p id="confirm-password-error" role="alert" className="mt-1 text-xs text-red-700">
                The two passwords don’t match. Type the same password in both boxes.
              </p>
            )}
          </div>

          {reset.isError && <ErrorNote error={reset.error} />}

          <button type="submit" disabled={reset.isPending} className={`${btnPrimary} w-full`}>
            {reset.isPending ? 'Resetting…' : 'Reset password'}
          </button>
        </form>

        <p className="mt-5 text-center text-sm">
          <button
            type="button"
            onClick={() => {
              setQuestion(null)
              lookup.reset()
            }}
            className="text-ink-600 underline underline-offset-2 hover:text-ink-800"
          >
            Wrong account? Start over
          </button>
        </p>
      </AuthLayout>
    )
  }

  // Step 1: which account.
  return (
    <AuthLayout title="Forgot your password?" subtitle="Answer your security question to set a new one.">
      <form onSubmit={onLookupSubmit} className="space-y-4">
        <div>
          <label htmlFor="email" className="mb-1 block text-sm font-medium">
            Email
          </label>
          <input
            id="email"
            type="email"
            value={email}
            onChange={(e) => {
              lookup.reset()
              setEmail(e.target.value)
            }}
            required
            autoComplete="email"
            placeholder="you@example.com"
            className={inputClass}
          />
        </div>

        {lookup.isError && !noQuestionSet && <ErrorNote error={lookup.error} />}
        {noQuestionSet && (
          // Not a red ErrorNote: this isn't a mistake on their part, it's an
          // account old enough to predate this feature - same "calm, brass-toned
          // note" treatment the app already uses for other expected, non-error
          // states (e.g. Discussion.tsx's spoiler-gating hint).
          <p role="note" className="rounded-lg bg-brass-50 px-4 py-3 text-sm text-brass-900">
            {lookup.error instanceof ApiError ? lookup.error.message : null}
          </p>
        )}

        <button type="submit" disabled={lookup.isPending} className={`${btnPrimary} w-full`}>
          {lookup.isPending ? 'Looking up…' : 'Continue'}
        </button>
      </form>

      {config.data?.email_features_enabled && (
        <p className="mt-4 text-center text-sm">
          <Link to="/forgot-password/email" className="text-ink-600 underline underline-offset-2 hover:text-ink-800">
            Prefer an emailed reset link instead?
          </Link>
        </p>
      )}

      <p className="mt-5 text-center text-sm text-ink-600">
        <Link to="/login" className="font-semibold text-burgundy-800 underline underline-offset-2 hover:text-burgundy-900">
          Back to sign in
        </Link>
      </p>
    </AuthLayout>
  )
}
