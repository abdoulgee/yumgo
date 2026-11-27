/**
 * The invitation landing page.
 *
 * Flow: open the link -> if signed out, go to login carrying `next` -> return
 * here automatically after logging in -> accept or reject.
 *
 * The preview is readable without an account so the invited party can see the
 * terms before deciding whether to register at all.
 */

import { useEffect, useState } from 'react'
import { Navigate, useNavigate, useParams } from 'react-router-dom'

import Alert from '../../components/Alert'
import Button from '../../components/Button'
import Panel from '../../components/Panel'
import StatusBadge from '../../components/escrow/StatusBadge'
import { api } from '../../api/client'
import { useAuth } from '../../context/AuthContext'
import { formatDateTime, formatMoney } from '../../utils/format'
import { site, trust } from '../../config/site'

export default function InvitePage() {
  const { token } = useParams()
  const navigate = useNavigate()
  const { isAuthenticated, loading: authLoading } = useAuth()

  const [invite, setInvite] = useState(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [busy, setBusy] = useState('')

  useEffect(() => {
    if (authLoading) return undefined

    const controller = new AbortController()
    let cancelled = false

    setLoading(true)
    api
      .previewInvite(token, controller.signal)
      .then((data) => {
        if (!cancelled) setInvite(data)
      })
      .catch((previewError) => {
        if (!cancelled && previewError.name !== 'AbortError') setError(previewError.message)
      })
      .finally(() => {
        if (!cancelled) setLoading(false)
      })

    return () => {
      cancelled = true
      controller.abort()
    }
  }, [token, authLoading, isAuthenticated])

  async function accept() {
    setBusy('accept')
    setError('')
    try {
      const escrow = await api.acceptInvite(token)
      navigate(`/escrows/${escrow.id}`, { replace: true })
    } catch (acceptError) {
      setError(acceptError.message)
      setBusy('')
    }
  }

  async function reject() {
    if (!window.confirm('Decline this invitation? The buyer will be notified.')) return
    setBusy('reject')
    setError('')
    try {
      await api.rejectInvite(token)
      navigate('/dashboard', { replace: true })
    } catch (rejectError) {
      setError(rejectError.message)
      setBusy('')
    }
  }

  if (authLoading || loading) {
    return (
      <div className="section">
        <div className="wrap">
          <p className="muted">Loading invitation&hellip;</p>
        </div>
      </div>
    )
  }

  if (!invite) {
    return (
      <div className="section">
        <div className="wrap">
          <Panel title="Invitation not found" narrow>
            <Alert variant="error">
              {error || 'This invitation link is not valid.'}
            </Alert>
            <p className="small muted">
              Invitation links expire, and a buyer can replace one at any time. Ask them to send
              you a fresh link.
            </p>
            <Button to="/" variant="secondary">
              Back to home
            </Button>
          </Panel>
        </div>
      </div>
    )
  }

  // Already a member — nothing to decide, just go to the escrow.
  if (invite.already_member && isAuthenticated) {
    return <Navigate to={`/escrows/${invite.escrow_id}`} replace />
  }

  return (
    <div className="section">
      <div className="wrap">
        <Panel title="You have been invited to an escrow" narrow>
          <p className="small muted">
            <strong>{invite.buyer}</strong> wants to trade with you through {site.name} as the
            Buyer. If you accept, you join as the <strong>Seller</strong> and an Escrow Admin
            oversees the transaction.
          </p>

          <Alert variant="error">{error}</Alert>

          <table className="datatable invite-table">
            <tbody>
              <tr>
                <th scope="row">Item</th>
                <td>{invite.title}</td>
              </tr>
              <tr>
                <th scope="row">Amount</th>
                <td>
                  <strong>{formatMoney(invite.amount, invite.currency_label)}</strong>
                </td>
              </tr>
              <tr>
                <th scope="row">Buyer</th>
                <td>{invite.buyer}</td>
              </tr>
              <tr>
                <th scope="row">Reference</th>
                <td className="mono">{invite.reference}</td>
              </tr>
              <tr>
                <th scope="row">Status</th>
                <td>
                  <StatusBadge status={invite.status} label={invite.status_label} />
                </td>
              </tr>
              <tr>
                <th scope="row">Escrow expires</th>
                <td>{formatDateTime(invite.expires_at)}</td>
              </tr>
              <tr>
                <th scope="row">Link expires</th>
                <td>{formatDateTime(invite.invite_expires_at)}</td>
              </tr>
            </tbody>
          </table>

          {invite.description && (
            <>
              <h3>What is being sold</h3>
              <p className="escrow-description">{invite.description}</p>
            </>
          )}

          {invite.blocked_reason ? (
            <Alert variant="error">{invite.blocked_reason}</Alert>
          ) : !isAuthenticated ? (
            <div className="invite-actions">
              <p className="small muted">
                Log in or create a free account to accept. You will come straight back here.
              </p>
              <Button to={`/login?next=/invite/${token}`} block>
                Log in to accept
              </Button>
              <Button to={`/register?next=/invite/${token}`} variant="secondary" block>
                Create a free account
              </Button>
            </div>
          ) : (
            <div className="invite-actions">
              <Button block onClick={accept} disabled={Boolean(busy)}>
                {busy === 'accept' ? 'Joining…' : 'Accept and join as Seller'}
              </Button>
              <Button variant="secondary" block onClick={reject} disabled={Boolean(busy)}>
                {busy === 'reject' ? 'Declining…' : 'Decline'}
              </Button>
              <p className="field-hint">
                Accepting adds you to the escrow and opens the chat with the buyer and the Escrow
                Admin. No funds move until the buyer confirms funding.
              </p>
            </div>
          )}
        </Panel>

        <p className="center small muted" style={{ marginTop: '14px' }}>
          {trust.since} &middot; {trust.years} of secure escrow &middot; {trust.reviews}
        </p>
      </div>
    </div>
  )
}
