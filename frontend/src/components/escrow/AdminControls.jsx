import { useState } from 'react'

import Alert from '../Alert'
import Button from '../Button'
import Panel from '../Panel'
import { api } from '../../api/client'
import { CLOSED_STATUSES } from '../../config/escrow'
import { formatAmount } from '../../utils/format'

/**
 * Staff controls shown inside an escrow.
 *
 * Calls the same audited admin endpoints as the admin area rather than
 * duplicating the logic — this is a shortcut to the work, not a second way of
 * doing it. Visible only to staff; the server enforces that independently.
 */
export default function AdminControls({ escrow, onChanged }) {
  const [busy, setBusy] = useState('')
  const [error, setError] = useState('')

  const pending = (escrow.transactions || []).filter((tx) => tx.status === 'PENDING')
  const closed = CLOSED_STATUSES.includes(escrow.status)

  async function run(key, work) {
    setBusy(key)
    setError('')
    try {
      await work()
      await onChanged()
    } catch (runError) {
      setError(runError.message)
    } finally {
      setBusy('')
    }
  }

  function confirm(tx) {
    const isDeposit = tx.kind === 'DEPOSIT'
    const question = isDeposit
      ? `Confirm the deposit of ${formatAmount(tx.amount)} ${tx.currency_label}?\n\n` +
        'Check the receiving wallet first. This takes the escrow live and tells ' +
        'the seller to deliver.'
      : `Confirm you have sent ${formatAmount(tx.amount)} ${tx.currency_label} ` +
        'to the seller?\n\nOnly confirm after the payout has actually left.'
    if (!window.confirm(question)) return

    const hash = window.prompt('Transaction hash (optional, recorded in the audit trail):') || ''
    run(tx.id, () => api.admin.confirmTransaction(tx.id, { tx_hash: hash }))
  }

  function reject(tx) {
    const reason = window.prompt(
      'Why is this being rejected?\n\nThe reason is shown to both parties in the escrow chat.'
    )
    if (!reason?.trim()) return
    run(tx.id, () => api.admin.rejectTransaction(tx.id, reason))
  }

  function cancelEscrow() {
    const reason = window.prompt(
      'Cancel this escrow?\n\nAny unreleased balance must be refunded to the buyer ' +
        'out of band. Reason:'
    )
    if (!reason?.trim()) return
    run('cancel', () => api.admin.cancelEscrow(escrow.id, reason))
  }

  return (
    <Panel title="Admin controls">
      <p className="small muted">
        You are staff. These actions are recorded in the audit log against your account.
      </p>

      <Alert variant="error">{error}</Alert>

      {pending.length === 0 ? (
        <p className="small muted">No payments waiting on a decision.</p>
      ) : (
        pending.map((tx) => (
          <div key={tx.id} className="action-block">
            <div className="small">
              <strong>{tx.kind_label}</strong>
              {tx.stage !== 'FULL' && ` · ${tx.stage_label}`}
              <br />
              <span className="mono">{tx.reference}</span> ·{' '}
              {formatAmount(tx.amount)} {tx.currency_label}
              {tx.requested_by && <> · from {tx.requested_by}</>}
            </div>

            <div className="admin-actions">
              <Button
                className="btn--small"
                onClick={() => confirm(tx)}
                disabled={Boolean(busy)}
              >
                {busy === tx.id ? 'Working…' : 'Confirm'}
              </Button>
              <Button
                variant="secondary"
                className="btn--small"
                onClick={() => reject(tx)}
                disabled={Boolean(busy)}
              >
                Reject
              </Button>
            </div>

            <p className="field-hint">
              {tx.kind === 'DEPOSIT'
                ? 'Confirming takes the escrow live.'
                : 'Confirm only once the payout has actually been sent.'}
            </p>
          </div>
        ))
      )}

      {!closed && (
        <div className="action-block">
          <Button variant="secondary" block onClick={cancelEscrow} disabled={Boolean(busy)}>
            {busy === 'cancel' ? 'Cancelling…' : 'Cancel and refund'}
          </Button>
          <p className="field-hint">
            Unwinds the escrow with a refund owed to the buyer. To simply finish an
            escrow, use <strong>Close escrow</strong> below.
          </p>
        </div>
      )}
    </Panel>
  )
}
