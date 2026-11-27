import { useCallback, useEffect, useState } from 'react'
import { Link, useParams, useSearchParams } from 'react-router-dom'

import Alert from '../../components/Alert'
import Button from '../../components/Button'
import Panel from '../../components/Panel'
import ChatPanel from '../../components/chat/ChatPanel'
import AdminControls from '../../components/escrow/AdminControls'
import CopyField from '../../components/escrow/CopyField'
import PaymentInstructions from '../../components/escrow/PaymentInstructions'
import PaymentProgress from '../../components/escrow/PaymentProgress'
import StatusBadge from '../../components/escrow/StatusBadge'
import TransactionTable from '../../components/escrow/TransactionTable'
import { api } from '../../api/client'
import { useAuth } from '../../context/AuthContext'
import { ACTION_LABELS, CLOSED_STATUSES } from '../../config/escrow'
import { formatDateTime, formatMoney, timeRemaining } from '../../utils/format'

export default function EscrowDetail() {
  const { escrowId } = useParams()
  const { isStaff } = useAuth()
  const [searchParams] = useSearchParams()
  const justCreated = searchParams.get('created') === '1'

  const [escrow, setEscrow] = useState(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [actionError, setActionError] = useState('')
  const [busyAction, setBusyAction] = useState('')

  const load = useCallback(
    async (signal) => {
      try {
        const data = await api.getEscrow(escrowId, signal)
        setEscrow(data)
        setError('')
      } catch (loadError) {
        if (loadError.name !== 'AbortError') setError(loadError.message)
      } finally {
        setLoading(false)
      }
    },
    [escrowId]
  )

  useEffect(() => {
    const controller = new AbortController()
    setLoading(true)
    load(controller.signal)
    return () => controller.abort()
  }, [load])

  // A status change pushed over the chat socket refreshes the whole record,
  // so the action buttons and history stay in step with the conversation.
  const handleStatusChange = useCallback(() => {
    load()
  }, [load])

  async function runAction(action) {
    const config = ACTION_LABELS[action]
    if (config?.confirm && !window.confirm(config.confirm)) return

    setBusyAction(action)
    setActionError('')
    try {
      const updated = await api.escrowAction(escrowId, action)
      setEscrow(updated)
    } catch (runError) {
      setActionError(runError.message)
    } finally {
      setBusyAction('')
    }
  }

  async function reissueInvite() {
    setBusyAction('invite')
    setActionError('')
    try {
      await api.reissueInvite(escrowId)
      await load()
    } catch (inviteError) {
      setActionError(inviteError.message)
    } finally {
      setBusyAction('')
    }
  }

  if (loading) {
    return (
      <div className="section">
        <div className="wrap">
          <p className="muted">Loading escrow&hellip;</p>
        </div>
      </div>
    )
  }

  if (error || !escrow) {
    return (
      <div className="section">
        <div className="wrap">
          <Panel title="Escrow unavailable" narrow>
            <Alert variant="error">{error || 'This escrow could not be loaded.'}</Alert>
            <Button to="/dashboard" variant="secondary">
              Back to My Escrows
            </Button>
          </Panel>
        </div>
      </div>
    )
  }

  // Staff get cancel from the Admin controls panel, which takes a reason and
  // writes an audit entry. Offering it twice only raises the question of
  // which button is the right one.
  const actions = escrow.available_actions.filter(
    (action) => action !== 'invite' && !(isStaff && action === 'cancel')
  )
  const canInvite = escrow.available_actions.includes('invite')
  const isOpen = !CLOSED_STATUSES.includes(escrow.status)
  const isBuyer = escrow.my_role === 'BUYER'
  const showProgress = escrow.payment && Number(escrow.payment.released) > 0

  return (
    <div className="section">
      <div className="wrap">
        <nav className="breadcrumb small">
          <Link to="/dashboard">My Escrows</Link>
          <span aria-hidden="true">›</span>
          <span className="muted">{escrow.reference}</span>
        </nav>

        {justCreated && (
          <Alert variant="success">
            Escrow created. Send the invitation link below to the seller to get started.
          </Alert>
        )}

        <div className="escrow-header">
          <div>
            <h1>{escrow.title}</h1>
            <p className="escrow-header-meta muted small">
              <span className="mono">{escrow.reference}</span>
              <span aria-hidden="true">·</span>
              <span>You are the {escrow.my_role_label}</span>
              <span aria-hidden="true">·</span>
              <span>{isOpen ? timeRemaining(escrow.expires_at) : 'Closed'}</span>
            </p>
          </div>
          <div className="escrow-header-side">
            <div className="escrow-header-amount">
              {formatMoney(escrow.amount, escrow.currency_label)}
            </div>
            <StatusBadge status={escrow.status} label={escrow.status_label} />
          </div>
        </div>

        <div className="escrow-layout">
          <div className="escrow-main">
            {escrow.instructions && (
              <div className="escrow-pay">
                <PaymentInstructions instructions={escrow.instructions} />
              </div>
            )}

            {escrow.status === 'AWAITING_CONFIRMATION' && !isBuyer && (
              <Alert variant="info">
                The buyer has reported sending the funds. An Escrow Admin is verifying the
                payment, do not ship or transfer anything until the escrow is active.
              </Alert>
            )}

            <ChatPanel escrow={escrow} onStatusChange={handleStatusChange} />
          </div>

          <aside className="escrow-side">
            {isStaff && <AdminControls escrow={escrow} onChanged={load} />}

            {(actions.length > 0 || canInvite) && (
              <Panel title="Actions">
                <Alert variant="error">{actionError}</Alert>

                {canInvite && (
                  <div className="invite-block">
                    {escrow.invite_url ? (
                      <>
                        <CopyField value={escrow.invite_url} label="Invitation link" />
                        <p className="field-hint">
                          Anyone with this link can join as the Seller, so send it only to the
                          person you are trading with.
                        </p>
                      </>
                    ) : (
                      <p className="small muted">
                        The invitation link is no longer active
                        {escrow.invite_status === 'REJECTED' && ' — the invite was declined'}.
                        Generate a new one below.
                      </p>
                    )}
                    <Button
                      variant="secondary"
                      block
                      onClick={reissueInvite}
                      disabled={busyAction === 'invite'}
                    >
                      {busyAction === 'invite' ? 'Generating…' : 'Generate a new link'}
                    </Button>
                    <p className="field-hint">This immediately invalidates the previous link.</p>
                  </div>
                )}

                {actions.map((action) => (
                  <div key={action} className="action-block">
                    <Button
                      block
                      variant={action === 'cancel' ? 'secondary' : 'primary'}
                      onClick={() => runAction(action)}
                      disabled={Boolean(busyAction)}
                    >
                      {busyAction === action ? 'Working…' : ACTION_LABELS[action].label}
                    </Button>
                    <p className="field-hint">{ACTION_LABELS[action].hint}</p>
                  </div>
                ))}
              </Panel>
            )}

            <Panel title="Details">
              <table className="datatable">
                <tbody>
                  <tr>
                    <th scope="row">Amount</th>
                    <td>{formatMoney(escrow.amount, escrow.currency_label)}</td>
                  </tr>
                  <tr>
                    <th scope="row">Status</th>
                    <td>{escrow.status_label}</td>
                  </tr>
                  <tr>
                    <th scope="row">Expiration</th>
                    <td>
                      {escrow.expiration_days} day{escrow.expiration_days === 1 ? '' : 's'}
                      <br />
                      <span className="small muted">{formatDateTime(escrow.expires_at)}</span>
                    </td>
                  </tr>
                  <tr>
                    <th scope="row">Created</th>
                    <td>{formatDateTime(escrow.created_at)}</td>
                  </tr>
                </tbody>
              </table>

              {escrow.description && (
                <>
                  <hr />
                  <h3>Description</h3>
                  <p className="escrow-description">{escrow.description}</p>
                </>
              )}
            </Panel>

            {showProgress && (
              <Panel title="Funds">
                <PaymentProgress
                  payment={escrow.payment}
                  currencyLabel={escrow.currency_label}
                  status={escrow.status}
                />
              </Panel>
            )}

            <Panel title="Payment log">
              <TransactionTable transactions={escrow.transactions} />
            </Panel>

            <Panel title="Parties">
              <ul className="party-list">
                {escrow.members.map((member) => (
                  <li key={member.role}>
                    <span className="party-name">{member.username}</span>
                    <span className="party-role">{member.role_label}</span>
                  </li>
                ))}
                {!escrow.members.some((member) => member.role === 'SELLER') && (
                  <li className="party-pending muted small">Seller — not yet joined</li>
                )}
              </ul>
            </Panel>

            <Panel title="History">
              <ol className="history">
                {escrow.history.map((event, index) => (
                  <li key={`${event.created_at}-${index}`}>
                    <div className="history-status">{event.to_status_label}</div>
                    <div className="small muted">
                      {formatDateTime(event.created_at)}
                      {event.changed_by ? ` · ${event.changed_by}` : ' · System'}
                    </div>
                    {event.note && <div className="small history-note">{event.note}</div>}
                  </li>
                ))}
              </ol>
            </Panel>
          </aside>
        </div>
      </div>
    </div>
  )
}
