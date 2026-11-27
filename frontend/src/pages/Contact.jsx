import { useState } from 'react'
import { Link } from 'react-router-dom'

import Alert from '../components/Alert'
import Button from '../components/Button'
import FormField from '../components/FormField'
import Panel from '../components/Panel'
import { site, trust } from '../config/site'

const TOPICS = [
  { value: 'payment', label: 'A payment or deposit' },
  { value: 'dispute', label: 'A dispute on an escrow' },
  { value: 'account', label: 'My account' },
  { value: 'security', label: 'Reporting a security issue' },
  { value: 'other', label: 'Something else' },
]

/**
 * Contact form.
 *
 * There is no inbound-message endpoint in this build, so rather than pretend
 * to submit into a void, the form composes a pre-filled mail to support. The
 * user always ends up with a message they can see and send themselves.
 */
export default function Contact() {
  const [form, setForm] = useState({ topic: 'payment', reference: '', subject: '', message: '' })
  const [error, setError] = useState('')

  function handleChange(event) {
    const { name, value } = event.target
    setForm((current) => ({ ...current, [name]: value }))
  }

  function handleSubmit(event) {
    event.preventDefault()
    if (!form.subject.trim() || !form.message.trim()) {
      setError('Add a subject and a message so we know how to help.')
      return
    }
    setError('')

    const topic = TOPICS.find((option) => option.value === form.topic)?.label
    const body = [
      `Topic: ${topic}`,
      form.reference.trim() && `Escrow reference: ${form.reference.trim()}`,
      '',
      form.message.trim(),
    ]
      .filter(Boolean)
      .join('\n')

    window.location.href = `mailto:${site.supportEmail}?subject=${encodeURIComponent(
      form.subject.trim()
    )}&body=${encodeURIComponent(body)}`
  }

  return (
    <div className="section">
      <div className="wrap">
        <nav className="breadcrumb small">
          <Link to="/">Home</Link>
          <span aria-hidden="true">›</span>
          <span className="muted">Contact</span>
        </nav>

        <div className="contact-layout">
          <Panel title="Contact support">
            <p className="small muted">
              Quote your escrow reference (the <span className="mono">YG-</span> code) if your
              question is about a specific transaction, it is the fastest way to get a
              useful answer.
            </p>

            <Alert variant="error">{error}</Alert>

            <form onSubmit={handleSubmit} noValidate>
              <div className="field">
                <label className="field-label" htmlFor="contact-topic">
                  What is this about?
                </label>
                <select
                  id="contact-topic"
                  name="topic"
                  className="field-input"
                  value={form.topic}
                  onChange={handleChange}
                >
                  {TOPICS.map((option) => (
                    <option key={option.value} value={option.value}>
                      {option.label}
                    </option>
                  ))}
                </select>
              </div>

              <FormField
                label="Escrow reference"
                name="reference"
                value={form.reference}
                onChange={handleChange}
                placeholder="YG-XXXXXX (optional)"
                maxLength={16}
              />

              <FormField
                label="Subject"
                name="subject"
                value={form.subject}
                onChange={handleChange}
                required
                maxLength={120}
              />

              <div className="field">
                <label className="field-label" htmlFor="contact-message">
                  Message <span aria-hidden="true" className="muted">*</span>
                </label>
                <textarea
                  id="contact-message"
                  name="message"
                  className="field-input"
                  rows={6}
                  value={form.message}
                  onChange={handleChange}
                  maxLength={4000}
                  required
                />
              </div>

              <Button type="submit" block>
                Open in your email app
              </Button>
              <p className="field-hint">
                This opens a pre-filled message in your own email client, so you keep a copy of
                what you sent.
              </p>
            </form>
          </Panel>

          <div className="contact-aside">
            <Panel title="Direct">
              <table className="datatable">
                <tbody>
                  <tr>
                    <th scope="row">Support</th>
                    <td>
                      <a href={`mailto:${site.supportEmail}`}>{site.supportEmail}</a>
                    </td>
                  </tr>
                  <tr>
                    <th scope="row">Response time</th>
                    <td>Within one business day</td>
                  </tr>
                  <tr>
                    <th scope="row">Payments desk</th>
                    <td>Deposits and releases are reviewed continuously</td>
                  </tr>
                </tbody>
              </table>
            </Panel>

            <Panel title="Before you write">
              <ul className="contact-links">
                <li>
                  <Link to="/crypto-payment-policy">Crypto Payment Policy</Link> how
                  deposits, confirmation and the two-stage release work
                </li>
                <li>
                  <Link to="/#faq">FAQ</Link> the questions we answer most often
                </li>
                <li>
                  <Link to="/terms">Terms of Service</Link> and{' '}
                  <Link to="/privacy">Privacy Policy</Link>
                </li>
              </ul>
              <p className="small muted">
                {trust.since} &middot; {trust.years} of escrow experience.
              </p>
            </Panel>
          </div>
        </div>
      </div>
    </div>
  )
}
