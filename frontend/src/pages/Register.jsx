import { useState } from 'react'
import { Link, useLocation, useNavigate, useSearchParams } from 'react-router-dom'

import Alert from '../components/Alert'
import AuthAside from '../components/AuthAside'
import Button from '../components/Button'
import FormField from '../components/FormField'
import Panel from '../components/Panel'
import { useAuth } from '../context/AuthContext'
import { useAvailability } from '../hooks/useAvailability'
import { site } from '../config/site'
import { redirectFrom } from '../utils/redirect'
import {
  validateConfirmPassword,
  validateEmail,
  validatePassword,
  validateUsername,
} from '../utils/validation'

const EMPTY_FORM = { username: '', email: '', password: '', confirmPassword: '' }

export default function Register() {
  const { register } = useAuth()
  const navigate = useNavigate()
  const location = useLocation()
  const [searchParams] = useSearchParams()

  const [form, setForm] = useState(EMPTY_FORM)
  const [touched, setTouched] = useState({})
  const [error, setError] = useState('')
  const [submitting, setSubmitting] = useState(false)

  const fieldErrors = {
    username: validateUsername(form.username),
    email: validateEmail(form.email),
    password: validatePassword(form.password),
    confirmPassword: validateConfirmPassword(form.password, form.confirmPassword),
  }

  // Only query the server once the value could plausibly be accepted.
  const usernameStatus = useAvailability('username', form.username, {
    enabled: !fieldErrors.username,
  })
  const emailStatus = useAvailability('email', form.email, { enabled: !fieldErrors.email })

  function handleChange(event) {
    const { name, value } = event.target
    setForm((current) => ({ ...current, [name]: value }))
  }

  function handleBlur(event) {
    const { name } = event.target
    setTouched((current) => ({ ...current, [name]: true }))
  }

  /** Show a field error only after the user has left the field. */
  function errorFor(name) {
    return touched[name] ? fieldErrors[name] : ''
  }

  function availabilityHint(name, status, label) {
    if (fieldErrors[name] && touched[name]) return {}
    if (status === 'checking') return { hint: 'Checking availability…' }
    if (status === 'available') return { success: `That ${label} is available.` }
    if (status === 'taken') return { error: `That ${label} is already taken.` }
    return {}
  }

  async function handleSubmit(event) {
    event.preventDefault()
    setError('')
    setTouched({ username: true, email: true, password: true, confirmPassword: true })

    const firstError = Object.values(fieldErrors).find(Boolean)
    if (firstError) {
      setError('Please fix the highlighted fields.')
      return
    }

    setSubmitting(true)
    try {
      await register({
        username: form.username.trim(),
        email: form.email.trim(),
        password: form.password,
      })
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
        <Panel title={`Create your free ${site.name} account`}>
          <p className="small muted">
            No email confirmation, no phone number and no KYC documents &mdash; you can open a
            transaction straight away.
          </p>

          <Alert variant="error">{error}</Alert>

          <form onSubmit={handleSubmit} noValidate>
            <FormField
              label="Username"
              name="username"
              value={form.username}
              onChange={handleChange}
              onBlur={handleBlur}
              autoComplete="username"
              required
              disabled={submitting}
              maxLength={32}
              error={errorFor('username')}
              {...availabilityHint('username', usernameStatus, 'username')}
            />

            <FormField
              label="Email address"
              name="email"
              type="email"
              value={form.email}
              onChange={handleChange}
              onBlur={handleBlur}
              autoComplete="email"
              required
              disabled={submitting}
              maxLength={255}
              error={errorFor('email')}
              {...availabilityHint('email', emailStatus, 'email address')}
            />

            <FormField
              label="Password"
              name="password"
              type="password"
              value={form.password}
              onChange={handleChange}
              onBlur={handleBlur}
              autoComplete="new-password"
              required
              disabled={submitting}
              maxLength={128}
              error={errorFor('password')}
              hint={
                errorFor('password') ? undefined : 'At least 8 characters, with a letter and a number.'
              }
            />

            <FormField
              label="Confirm password"
              name="confirmPassword"
              type="password"
              value={form.confirmPassword}
              onChange={handleChange}
              onBlur={handleBlur}
              autoComplete="new-password"
              required
              disabled={submitting}
              maxLength={128}
              error={errorFor('confirmPassword')}
            />

            <Button type="submit" block disabled={submitting}>
              {submitting ? 'Creating account…' : 'Create account'}
            </Button>

            <div className="form-footer">
              Already registered?{' '}
              <Link to={`/login${searchParams.get('next') ? `?next=${encodeURIComponent(searchParams.get('next'))}` : ''}`}>
                Log in
              </Link>
            </div>
          </form>
        </Panel>

        <AuthAside heading={`Open your ${site.name} account`} />
      </div>
    </div>
  )
}
