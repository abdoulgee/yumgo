import { useState } from 'react'
import { Link, useLocation, useNavigate, useSearchParams } from 'react-router-dom'

import Alert from '../components/Alert'
import AuthAside from '../components/AuthAside'
import Button from '../components/Button'
import FormField from '../components/FormField'
import Panel from '../components/Panel'
import { useAuth } from '../context/AuthContext'
import { site } from '../config/site'
import { redirectFrom } from '../utils/redirect'

export default function Login() {
  const { login } = useAuth()
  const navigate = useNavigate()
  const location = useLocation()
  const [searchParams] = useSearchParams()

  const [form, setForm] = useState({ identifier: '', password: '', rememberMe: false })
  const [error, setError] = useState('')
  const [submitting, setSubmitting] = useState(false)

  function handleChange(event) {
    const { name, value, type, checked } = event.target
    setForm((current) => ({ ...current, [name]: type === 'checkbox' ? checked : value }))
  }

  async function handleSubmit(event) {
    event.preventDefault()
    setError('')

    if (!form.identifier.trim() || !form.password) {
      setError('Enter your username or email and your password.')
      return
    }

    setSubmitting(true)
    try {
      await login({
        identifier: form.identifier.trim(),
        password: form.password,
        rememberMe: form.rememberMe,
      })
      // Back to whatever sent them here — an invite link, or a protected page.
      navigate(redirectFrom(location, searchParams), { replace: true })
    } catch (err) {
      setError(err.message)
    } finally {
      setSubmitting(false)
    }
  }

  return (
    <div className="wrap">
      <div className="auth-layout">
        <Panel title="Log in to your account">
          <Alert variant="error">{error}</Alert>

          <form onSubmit={handleSubmit} noValidate>
            <FormField
              label="Username or email"
              name="identifier"
              value={form.identifier}
              onChange={handleChange}
              autoComplete="username"
              required
              disabled={submitting}
              maxLength={255}
            />

            <FormField
              label="Password"
              name="password"
              type="password"
              value={form.password}
              onChange={handleChange}
              autoComplete="current-password"
              required
              disabled={submitting}
              maxLength={128}
            />

            <label className="checkbox">
              <input
                type="checkbox"
                name="rememberMe"
                checked={form.rememberMe}
                onChange={handleChange}
                disabled={submitting}
              />
              Keep me logged in on this device
            </label>

            <Button type="submit" block disabled={submitting}>
              {submitting ? 'Logging in…' : 'Log in'}
            </Button>

            <div className="form-footer">
              New to {site.name}?{' '}
              <Link to={`/register${searchParams.get('next') ? `?next=${encodeURIComponent(searchParams.get('next'))}` : ''}`}>
                Create a free account
              </Link>
            </div>
          </form>
        </Panel>

        <AuthAside heading={`Welcome back to ${site.name}`} />
      </div>
    </div>
  )
}
