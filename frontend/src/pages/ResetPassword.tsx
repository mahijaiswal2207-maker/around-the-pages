import { useState, type FormEvent } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import { useResetPassword } from '../api/hooks'
import { AuthLayout } from '../components/AuthLayout'
import { ErrorNote } from '../components/ui'
import { btnPrimary, inputClass } from '../styles'

/** Lands here from the link a reset email sends (see
 * backend/app/services/email.py's reset_url, {FRONTEND_URL}/reset-password?token=...). */
export default function ResetPassword() {
  const [params] = useSearchParams()
  const token = params.get('token')
  const reset = useResetPassword()
  const [password, setPassword] = useState('')

  function onSubmit(e: FormEvent) {
    e.preventDefault()
    if (!token) return
    reset.mutate({ token, new_password: password })
  }

  return (
    <AuthLayout title="Choose a new password" subtitle="Almost there.">
      {!token ? (
        <ErrorNote error={new Error('This link is missing its reset token. Check the link in your email, or request a new one.')} />
      ) : reset.isSuccess ? (
        <p role="status" className="text-sm font-medium text-forest-700">
          {reset.data.message}
        </p>
      ) : (
        <form onSubmit={onSubmit} className="space-y-4">
          <div>
            <label htmlFor="password" className="mb-1 block text-sm font-medium">
              New password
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
          {reset.isError && <ErrorNote error={reset.error} />}
          <button type="submit" disabled={reset.isPending} className={`${btnPrimary} w-full`}>
            {reset.isPending ? 'Saving…' : 'Save new password'}
          </button>
        </form>
      )}

      <p className="mt-5 text-center text-sm text-ink-600">
        <Link to="/login" className="font-semibold text-burgundy-800 underline underline-offset-2 hover:text-burgundy-900">
          Back to sign in
        </Link>
      </p>
    </AuthLayout>
  )
}
