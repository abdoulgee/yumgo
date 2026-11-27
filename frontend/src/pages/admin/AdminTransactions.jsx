import { useState } from 'react'
import { Link, useSearchParams } from 'react-router-dom'

import Alert from '../../components/Alert'
import Button from '../../components/Button'
import Panel from '../../components/Panel'
import Pagination from '../../components/escrow/Pagination'
import { api } from '../../api/client'
import { TX_KINDS, TX_STATUSES, TX_STATUS_TONE } from '../../config/escrow'
import { useAdminList } from '../../hooks/useAdminList'
import { formatAmount, formatDateTime } from '../../utils/format'

const PAGE_SIZE = 25

/**
 * The review queue.
 *
 * Confirming means "I have checked the chain myself and the money moved".
 * The form asks for the hash so the audit trail records what was checked,
 * not just that someone clicked.
 */
export default function AdminTransactions() {
  const [searchParams, setSearchParams] = useSearchParams()

  const q = searchParams.get('q') || ''
  const kind = searchParams.get('kind') || ''
  const status = searchParams.get('status') || ''
  const page = Number(searchParams.get('page')) || 1

  const [reviewing, setReviewing] = useState(null)
  const [form, setForm] = useState({ tx_hash: '', address: '', note: '', reason: '' })
  const [busy, setBusy] = useState(false)
  const [actionError, setActionError] = useState('')

  const { result, loading, error, reload } = useAdminList(
    api.admin.transactions,
    { q, kind, status, page, page_size: PAGE_SIZE },
    [q, kind, status, page]
  )

  function update(changes, { resetPage = true } = {}) {
    const next = new URLSearchParams(searchParams)
    for (const [key, value] of Object.entries(changes)) {
      if (value) next.set(key, value)
      else next.delete(key)
    }
    if (resetPage) next.delete('page')
    setSearchParams(next, { replace: true })
  }

  function openReview(transaction) {
    setReviewing(transaction)
    setActionError('')
    setForm({ tx_hash: transaction.tx_hash || '', address: '', note: '', reason: '' })
  }

  async function confirm() {
    setBusy(true)
    setActionError('')
    try {
      await api.admin.confirmTransaction(reviewing.id, {
        tx_hash: form.tx_hash,
        address: form.address,
        note: form.note,
      })
      setReviewing(null)
      reload()
    } catch (confirmError) {
      setActionError(confirmError.message)
    } finally {
      setBusy(false)
    }
  }

  async function reject() {
    if (!form.reason.trim()) {
      setActionError('Give a reason so the parties know what went wrong.')
      return
    }
    setBusy(true)
    setActionError('')
    try {
      await api.admin.rejectTransaction(reviewing.id, form.reason)
      setReviewing(null)
      reload()
    } catch (rejectError) {
      setActionError(rejectError.message)
    } finally {
      setBusy(false)
    }
  }

  return (
    <>
      <Panel title="Transaction log">
        <div className="filters-row">
          <label className="filters-search">
            <span className="visually-hidden">Search transactions</span>
            <input
              type="search"
              className="field-input"
              placeholder="Search by reference, hash or address…"
              defaultValue={q}
              onKeyDown={(event) => {
                if (event.key === 'Enter') update({ q: event.target.value })
              }}
              onBlur={(event) => update({ q: event.target.value })}
            />
          </label>

          <select
            className="field-input filters-select"
            value={kind}
            onChange={(event) => update({ kind: event.target.value })}
            aria-label="Filter by type"
          >
            <option value="">Any type</option>
            {TX_KINDS.map((option) => (
              <option key={option.value} value={option.value}>
                {option.label}
              </option>
            ))}
          </select>

          <select
            className="field-input filters-select"
            value={status}
            onChange={(event) => update({ status: event.target.value })}
            aria-label="Filter by status"
          >
            <option value="">Any status</option>
            {TX_STATUSES.map((option) => (
              <option key={option.value} value={option.value}>
                {option.label}
              </option>
            ))}
          </select>
        </div>

        <Alert variant="error">{error}</Alert>

        {loading ? (
          <div className="empty-state">Loading&hellip;</div>
        ) : result.items.length === 0 ? (
          <div className="empty-state">No transactions match this view.</div>
        ) : (
          <div className="table-scroll">
            <table className="datatable datatable--grid">
              <thead>
                <tr>
                  <th scope="col">Reference</th>
                  <th scope="col">Escrow</th>
                  <th scope="col">Type</th>
                  <th scope="col">Amount</th>
                  <th scope="col">Requested by</th>
                  <th scope="col">Status</th>
                  <th scope="col">Date</th>
                  <th scope="col">
                    <span className="visually-hidden">Actions</span>
                  </th>
                </tr>
              </thead>
              <tbody>
                {result.items.map((tx) => (
                  <tr key={tx.id}>
                    <td className="mono">{tx.reference}</td>
                    <td>
                      <Link to={`/escrows/${tx.escrow_id}`} className="mono">
                        {tx.escrow_reference}
                      </Link>
                    </td>
                    <td className="nowrap">
                      {tx.kind_label}
                      {tx.stage !== 'FULL' && (
                        <div className="small muted">{tx.stage_label}</div>
                      )}
                    </td>
                    <td className="nowrap">
                      <strong>{formatAmount(tx.amount)}</strong> {tx.currency_label}
                    </td>
                    <td>{tx.requested_by || '—'}</td>
                    <td>
                      <span className={`badge badge--${TX_STATUS_TONE[tx.status] || 'wait'}`}>
                        {tx.status_label}
                      </span>
                      {tx.reviewed_by && (
                        <div className="small muted">by {tx.reviewed_by}</div>
                      )}
                    </td>
                    <td className="small nowrap">{formatDateTime(tx.created_at)}</td>
                    <td>
                      {tx.status === 'PENDING' && (
                        <Button
                          variant="secondary"
                          className="btn--small"
                          onClick={() => openReview(tx)}
                        >
                          Review
                        </Button>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}

        <Pagination
          page={result.page}
          pages={result.pages}
          total={result.total}
          pageSize={result.page_size}
          onChange={(next) => update({ page: String(next) }, { resetPage: false })}
        />
      </Panel>

      {reviewing && (
        <Panel
          title={`Review ${reviewing.reference} — ${reviewing.kind_label} ${
            reviewing.stage !== 'FULL' ? `(${reviewing.stage_label})` : ''
          }`}
        >
          <Alert variant="error">{actionError}</Alert>

          <table className="datatable">
            <tbody>
              <tr>
                <th scope="row">Escrow</th>
                <td className="mono">{reviewing.escrow_reference}</td>
              </tr>
              <tr>
                <th scope="row">Amount</th>
                <td>
                  <strong>
                    {formatAmount(reviewing.amount)} {reviewing.currency_label}
                  </strong>
                </td>
              </tr>
              <tr>
                <th scope="row">
                  {reviewing.kind === 'DEPOSIT' ? 'Paid to' : 'Requested by'}
                </th>
                <td className="mono">
                  {reviewing.kind === 'DEPOSIT'
                    ? reviewing.address || '—'
                    : reviewing.requested_by}
                </td>
              </tr>
              {reviewing.note && (
                <tr>
                  <th scope="row">Note from user</th>
                  <td>{reviewing.note}</td>
                </tr>
              )}
            </tbody>
          </table>

          <Alert variant="info">
            {reviewing.kind === 'DEPOSIT'
              ? 'Check the receiving wallet yourself before confirming. Confirming takes the escrow live and tells the seller to deliver.'
              : 'Send the payout to the seller first, then confirm here. Confirming records that the money has actually left.'}
          </Alert>

          <div className="field">
            <label className="field-label" htmlFor="review-hash">
              Transaction hash
            </label>
            <input
              id="review-hash"
              className="field-input mono"
              value={form.tx_hash}
              onChange={(event) => setForm({ ...form, tx_hash: event.target.value })}
              placeholder="Recorded in the audit trail"
            />
          </div>

          {reviewing.kind === 'RELEASE' && (
            <div className="field">
              <label className="field-label" htmlFor="review-address">
                Seller payout address
              </label>
              <input
                id="review-address"
                className="field-input mono"
                value={form.address}
                onChange={(event) => setForm({ ...form, address: event.target.value })}
              />
            </div>
          )}

          <div className="field">
            <label className="field-label" htmlFor="review-note">
              Note (optional)
            </label>
            <input
              id="review-note"
              className="field-input"
              value={form.note}
              onChange={(event) => setForm({ ...form, note: event.target.value })}
            />
          </div>

          <div className="admin-actions">
            <Button onClick={confirm} disabled={busy}>
              {busy ? 'Working…' : 'Confirm'}
            </Button>
            <Button variant="secondary" onClick={() => setReviewing(null)} disabled={busy}>
              Cancel
            </Button>
          </div>

          <hr />

          <div className="field">
            <label className="field-label" htmlFor="review-reason">
              Or reject, with a reason
            </label>
            <input
              id="review-reason"
              className="field-input"
              value={form.reason}
              onChange={(event) => setForm({ ...form, reason: event.target.value })}
              placeholder="e.g. Nothing received at that address"
            />
            <div className="field-hint">
              The reason is shown to both parties in the escrow chat.
            </div>
          </div>
          <Button variant="secondary" onClick={reject} disabled={busy}>
            Reject transaction
          </Button>
        </Panel>
      )}
    </>
  )
}
