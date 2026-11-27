import { useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'

import Alert from '../../components/Alert'
import Button from '../../components/Button'
import FormField from '../../components/FormField'
import Panel from '../../components/Panel'
import { api } from '../../api/client'
import { CURRENCIES, EXPIRATION_PERIODS } from '../../config/escrow'

const EMPTY_FORM = {
  title: '',
  description: '',
  amount: '',
  currency: 'BTC',
  expiration_days: 7,
}

/** Amounts are kept as strings end to end — a float would lose precision. */
function validateAmount(value) {
  const amount = value.trim()
  if (!amount) return 'Enter the amount to hold in escrow.'
  if (!/^\d*\.?\d*$/.test(amount) || amount === '.') return 'Amount must be a number.'
  if (Number(amount) <= 0) return 'Amount must be greater than zero.'

  const decimals = amount.split('.')[1]
  if (decimals && decimals.length > 8) return 'Amount supports at most 8 decimal places.'
  return ''
}

function validateTitle(value) {
  const title = value.trim()
  if (!title) return 'Give this escrow a title.'
  if (title.length < 3) return 'Title must be at least 3 characters.'
  if (title.length > 120) return 'Title must be 120 characters or fewer.'
  return ''
}

export default function CreateEscrow() {
  const navigate = useNavigate()

  const [form, setForm] = useState(EMPTY_FORM)
  const [touched, setTouched] = useState({})
  const [error, setError] = useState('')
  const [submitting, setSubmitting] = useState(false)

  const fieldErrors = {
    title: validateTitle(form.title),
    amount: validateAmount(form.amount),
  }

  function handleChange(event) {
    const { name, value } = event.target
    setForm((current) => ({ ...current, [name]: value }))
  }

  function handleBlur(event) {
    setTouched((current) => ({ ...current, [event.target.name]: true }))
  }

  async function handleSubmit(event) {
    event.preventDefault()
    setError('')
    setTouched({ title: true, amount: true })

    const firstError = Object.values(fieldErrors).find(Boolean)
    if (firstError) {
      setError('Please fix the highlighted fields.')
      return
    }

    setSubmitting(true)
    try {
      const escrow = await api.createEscrow({
        title: form.title.trim(),
        description: form.description.trim(),
        amount: form.amount.trim(),
        currency: form.currency,
        expiration_days: Number(form.expiration_days),
      })
      // Land on the detail page, where the invitation link is waiting.
      navigate(`/escrows/${escrow.id}?created=1`, { replace: true })
    } catch (createError) {
      setError(createError.message)
    } finally {
      setSubmitting(false)
    }
  }

  return (
    <div className="section">
      <div className="wrap">
        <nav className="breadcrumb small">
          <Link to="/dashboard">My Escrows</Link>
          <span aria-hidden="true">›</span>
          <span className="muted">Create Escrow</span>
        </nav>

        <Panel title="Create an escrow" narrow>
          <p className="small muted">
            You will be the <strong>Buyer</strong>. Once created, share the invitation link with
            the seller, an Escrow Admin is added to every transaction automatically.
          </p>

          <Alert variant="error">{error}</Alert>

          <form onSubmit={handleSubmit} noValidate>
            <FormField
              label="Escrow title"
              name="title"
              value={form.title}
              onChange={handleChange}
              onBlur={handleBlur}
              placeholder="e.g. Domain name transfer — example.com"
              required
              disabled={submitting}
              maxLength={120}
              error={touched.title ? fieldErrors.title : ''}
            />

            <div className="field">
              <label className="field-label" htmlFor="escrow-description">
                Description
              </label>
              <textarea
                id="escrow-description"
                name="description"
                className="field-input"
                rows={4}
                value={form.description}
                onChange={handleChange}
                disabled={submitting}
                maxLength={5000}
                placeholder="What is being sold, what counts as delivery, and any deadlines you have agreed."
              />
              <div className="field-hint">
                Both parties and the Escrow Admin can see this. Be specific, it is what a
                dispute is judged against.
              </div>
            </div>

            <div className="field-pair">
              <FormField
                label="Crypto amount"
                name="amount"
                value={form.amount}
                onChange={handleChange}
                onBlur={handleBlur}
                placeholder="0.05"
                inputMode="decimal"
                required
                disabled={submitting}
                maxLength={30}
                error={touched.amount ? fieldErrors.amount : ''}
              />

              <div className="field">
                <label className="field-label" htmlFor="escrow-currency">
                  Currency
                </label>
                <select
                  id="escrow-currency"
                  name="currency"
                  className="field-input"
                  value={form.currency}
                  onChange={handleChange}
                  disabled={submitting}
                >
                  {CURRENCIES.map((option) => (
                    <option key={option.value} value={option.value}>
                      {option.label}
                    </option>
                  ))}
                </select>
              </div>
            </div>

            <div className="field">
              <label className="field-label" htmlFor="escrow-expiration">
                Expiration period
              </label>
              <select
                id="escrow-expiration"
                name="expiration_days"
                className="field-input"
                value={form.expiration_days}
                onChange={handleChange}
                disabled={submitting}
              >
                {EXPIRATION_PERIODS.map((option) => (
                  <option key={option.value} value={option.value}>
                    {option.label}
                  </option>
                ))}
              </select>
              <div className="field-hint">
                If the escrow has not completed by then it expires automatically.
              </div>
            </div>

            <Button type="submit" block disabled={submitting}>
              {submitting ? 'Creating escrow…' : 'Create escrow'}
            </Button>
          </form>
        </Panel>
      </div>
    </div>
  )
}
