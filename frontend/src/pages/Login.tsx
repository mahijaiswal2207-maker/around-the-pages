import { useState, type FormEvent } from 'react'
import { Link, Navigate, useLocation, useNavigate } from 'react-router-dom'
import { ApiError } from '../api/client'
import { useAuthConfig, useLogin, useResendVerification } from '../api/hooks'
import { AuthLayout } from '../components/AuthLayout'
import { ErrorNote } from '../components/ui'
import { useAuth } from '../useAuth'
import { btnPrimary, btnSecondary, inputClass } from '../styles'

export default function Login() {
  const { user, isLoading } = useAuth()
  const navigate = useNavigate()
  const location = useLocation()
  const config = useAuthConfig()
  const login = useLogin()
  const resend = useResendVerification()

  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')

  if (!isLoading && user) return <Navigate to="/" replace />

  function onSubmit(e: FormEvent) {
    e.preventDefault()
    // No explicit redirect on success here: seeding the auth-cookie
    // query cache (see useLogin) flips useAuth().user, which the check above
    // then sends to "/" - one path in, whether you just signed in or arrived
    // already signed in, same as the old passwordless Join.tsx did for sessions.
    login.mutate({ email, password }, { onSuccess: () => navigate('/') })
  }

  // A one-off message handed over by whoever sent us here (Register, when it
  // created the account but couldn't sign in on its own) - see Register.tsx.
  const notice = (location.state as { notice?: string } | null)?.notice
  // "Forgot password?" only means something with email features on: without them
  // there's no emailed link to send (recovery is an admin job - see
  // backend/scripts/reset_password.py). Hidden until the config says so, rather than
  // shown and pulled back once it loads.
  const emailFeaturesOn = config.data?.email_features_enabled === true

  // "Please verify your email" is a distinct 403, not the generic 401 wrong-
  // credentials case (see routers/auth.py's login) - worth its own affordance
  // (resend the link) rather than just showing the error text.
  const needsVerification = login.isError && login.error instanceof ApiError && login.error.status === 403

  return (
    <AuthLayout title="Sign in" subtitle="Welcome back.">
      {notice && (
        <p role="status" className="mb-4 text-sm font-medium text-forest-700">
          {notice}
        </p>
      )}
      <form onSubmit={onSubmit} className="space-y-4">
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
          <div className="mb-1 flex items-center justify-between">
            <label htmlFor="password" className="block text-sm font-medium">
              Password
            </label>
            {emailFeaturesOn && (
              <Link to="/forgot-password" className="text-xs font-semibold text-burgundy-800 underline underline-offset-2 hover:text-burgundy-900">
                Forgot password?
              </Link>
            )}
          </div>
          <input
            id="password"
            type="password"
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            required
            autoComplete="current-password"
            className={inputClass}
          />
        </div>

        {login.isError && <ErrorNote error={login.error} />}
        {needsVerification && (
          <button
            type="button"
            onClick={() => resend.mutate(email)}
            disabled={resend.isPending || resend.isSuccess}
            className={btnSecondary}
          >
            {resend.isSuccess ? 'Verification email sent ✓' : resend.isPending ? 'Sending…' : 'Resend verification email'}
          </button>
        )}

        <button type="submit" disabled={login.isPending} className={`${btnPrimary} w-full`}>
          {login.isPending ? 'Signing in…' : 'Sign in'}
        </button>
      </form>

      <p className="mt-5 text-center text-sm text-ink-600">
        No account yet?{' '}
        <Link to="/register" className="font-semibold text-burgundy-800 underline underline-offset-2 hover:text-burgundy-900">
          Create one
        </Link>
      </p>
    </AuthLayout>
  )
}
