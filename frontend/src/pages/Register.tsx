import { useState, type FormEvent } from 'react'
import { Link, Navigate } from 'react-router-dom'
import { useRegister, useResendVerification } from '../api/hooks'
import { AuthLayout } from '../components/AuthLayout'
import { ErrorNote } from '../components/ui'
import { useAuth } from '../useAuth'
import { btnPrimary, btnSecondary, inputClass } from '../styles'

/**
 * Create an account: email + password + display name. Registering never signs
 * you in on its own (see backend's RegisterOut) - the account exists but is
 * unverified until the emailed link is clicked, so this ends on a "check your
 * inbox" state rather than redirecting into the app.
 */
export default function Register() {
  const { user, isLoading } = useAuth()
  const register = useRegister()
  const resend = useResendVerification()

  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [name, setName] = useState('')

  // Already signed in (e.g. arrived here by hand): nothing to do here.
  if (!isLoading && user) return <Navigate to="/" replace />

  function onSubmit(e: FormEvent) {
    e.preventDefault()
    register.mutate({ email, password, name })
  }

  if (register.isSuccess) {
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

        {register.isError && <ErrorNote error={register.error} />}

        <button type="submit" disabled={register.isPending} className={`${btnPrimary} w-full`}>
          {register.isPending ? 'Creating account…' : 'Create account'}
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
