import { useRef, useState, type FormEvent } from 'react'
import { Link, Navigate, useNavigate } from 'react-router-dom'
import { useAuthConfig, useLogin, useRegister, useResendVerification } from '../api/hooks'
import { AuthLayout } from '../components/AuthLayout'
import { ErrorNote } from '../components/ui'
import { useAuth } from '../useAuth'
import { btnPrimary, btnSecondary, inputClass } from '../styles'

/**
 * Create an account: email + password (typed twice) + display name. What happens
 * next depends on what the server says it did, not on a separately-fetched setting
 * (RegisterResult.verification_required), so this can't disagree with the backend:
 *   - email features ON: the account is unverified until the emailed link is
 *     clicked, so this ends on a "check your inbox" screen.
 *   - OFF: the account is already usable, so skip that screen entirely and sign
 *     straight in with the credentials just typed (and if that somehow fails, fall
 *     back to the login page with an "Account created" notice).
 */
export default function Register() {
  const { user, isLoading } = useAuth()
  const navigate = useNavigate()
  const config = useAuthConfig()
  const register = useRegister()
  const login = useLogin()
  const resend = useResendVerification()

  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [confirm, setConfirm] = useState('')
  const [name, setName] = useState('')
  const [securityQuestion, setSecurityQuestion] = useState('')
  const [securityAnswer, setSecurityAnswer] = useState('')
  const questions = config.data?.security_questions ?? []
  // The mismatch message waits until the person has finished with the confirm box
  // (left it, or tried to submit) instead of appearing after its first keystroke,
  // while they're still legitimately mid-way through typing it.
  const [confirmDone, setConfirmDone] = useState(false)
  const confirmRef = useRef<HTMLInputElement>(null)

  // Already signed in (e.g. arrived here by hand): nothing to do here.
  if (!isLoading && user) return <Navigate to="/" replace />

  const mismatch = confirmDone && confirm !== password

  function onSubmit(e: FormEvent) {
    e.preventDefault()
    if (confirm !== password) {
      setConfirmDone(true)
      confirmRef.current?.focus()
      return
    }
    register.mutate(
      { email, password, name, security_question: securityQuestion, security_answer: securityAnswer },
      {
        onSuccess: (result) => {
          if (result.verification_required) return // the "check your inbox" screen below takes over
          login.mutate(
            { email, password },
            {
              onSuccess: () => navigate('/'),
              onError: () => navigate('/login', { state: { notice: 'Account created, please log in.' } }),
            },
          )
        },
      },
    )
  }

  // Covers both requests (register, then the automatic sign-in) so the button
  // doesn't flicker back to "Create account" between them.
  const busy =
    register.isPending || login.isPending || (register.isSuccess && !register.data.verification_required)

  if (register.isSuccess && register.data.verification_required) {
    return (
      <AuthLayout title="Check your inbox" subtitle="One more step before you're in.">
        <p className="text-ink-700">
          We’ve sent a verification link to <span className="font-semibold text-ink-900">{register.data.email}</span>.
          Click it to finish setting up your account, then{' '}
          <Link to="/login" className="font-semibold text-burgundy-800 underline underline-offset-2">
            sign in
          </Link>
          .
        </p>
        <button
          type="button"
          onClick={() => resend.mutate(register.data.email)}
          disabled={resend.isPending || resend.isSuccess}
          className={`${btnSecondary} mt-4`}
        >
          {resend.isSuccess ? 'Email sent ✓' : resend.isPending ? 'Sending…' : "Didn't get it? Resend"}
        </button>
      </AuthLayout>
    )
  }

  return (
    <AuthLayout title="Create your account" subtitle="Set up your login, then join or start a club.">
      <form onSubmit={onSubmit} className="space-y-4">
        <div>
          <label htmlFor="name" className="mb-1 block text-sm font-medium">
            Your name
          </label>
          <input
            id="name"
            value={name}
            onChange={(e) => setName(e.target.value)}
            required
            maxLength={80}
            autoComplete="name"
            placeholder="How the club should see you"
            className={inputClass}
          />
        </div>
        <div>
          <label htmlFor="email" className="mb-1 block text-sm font-medium">
            Email
          </label>
          <input
            id="email"
            type="email"
            value={email}
            onChange={(e) => setEmail(e.target.value)}
            required
            autoComplete="email"
            placeholder="you@example.com"
            className={inputClass}
          />
        </div>
        <div>
          <label htmlFor="password" className="mb-1 block text-sm font-medium">
            Password
          </label>
          <input
            id="password"
            type="password"
            value={password}
            onChange={(e) => setPassword(e.target.value)}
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
            Confirm password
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

        <div>
          <label htmlFor="security-question" className="mb-1 block text-sm font-medium">
            Security question
          </label>
          <select
            id="security-question"
            value={securityQuestion}
            onChange={(e) => setSecurityQuestion(e.target.value)}
            required
            disabled={config.isPending}
            className={inputClass}
          >
            <option value="" disabled>
              {config.isPending ? 'Loading…' : 'Choose one'}
            </option>
            {questions.map((q) => (
              <option key={q} value={q}>
                {q}
              </option>
            ))}
          </select>
          <p className="mt-1 text-xs text-ink-600">
            Lets you reset your own password later without an email - see "Forgot password?" on the sign-in page.
          </p>
        </div>
        <div>
          <label htmlFor="security-answer" className="mb-1 block text-sm font-medium">
            Answer
          </label>
          <input
            id="security-answer"
            value={securityAnswer}
            onChange={(e) => setSecurityAnswer(e.target.value)}
            required
            maxLength={200}
            autoComplete="off"
            placeholder="Something only you'd know"
            className={inputClass}
          />
        </div>

        {register.isError && <ErrorNote error={register.error} />}

        <button type="submit" disabled={busy || config.isPending} className={`${btnPrimary} w-full`}>
          {busy ? 'Creating account…' : 'Create account'}
        </button>
      </form>

      <p className="mt-5 text-center text-sm text-ink-600">
        Already have an account?{' '}
        <Link to="/login" className="font-semibold text-burgundy-800 underline underline-offset-2 hover:text-burgundy-900">
          Sign in
        </Link>
      </p>
    </AuthLayout>
  )
}
