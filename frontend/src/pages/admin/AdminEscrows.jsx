import { Link, useSearchParams } from 'react-router-dom'

import Alert from '../../components/Alert'
import Panel from '../../components/Panel'
import Pagination from '../../components/escrow/Pagination'
import StatusBadge from '../../components/escrow/StatusBadge'
import { api } from '../../api/client'
import { CURRENCIES, STATUSES } from '../../config/escrow'
import { useAdminList } from '../../hooks/useAdminList'
import { formatAmount, formatDateTime } from '../../utils/format'

const PAGE_SIZE = 25

export default function AdminEscrows() {
  const [searchParams, setSearchParams] = useSearchParams()
  const q = searchParams.get('q') || ''
  const status = searchParams.get('status') || ''
  const currency = searchParams.get('currency') || ''
  const needsAction = searchParams.get('needs_action') === '1'
  const page = Number(searchParams.get('page')) || 1

  const { result, loading, error } = useAdminList(
    api.admin.escrows,
    { q, status, currency, needs_action: needsAction, page, page_size: PAGE_SIZE },
    [q, status, currency, needsAction, page]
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

  return (
    <Panel title="Escrows">
      <div className="filters-row">
        <label className="filters-search">
          <span className="visually-hidden">Search escrows</span>
          <input
            type="search"
            className="field-input"
            placeholder="Search by title or reference…"
            defaultValue={q}
            onKeyDown={(event) => {
              if (event.key === 'Enter') update({ q: event.target.value })
            }}
            onBlur={(event) => update({ q: event.target.value })}
          />
        </label>

        <select
          className="field-input filters-select"
          value={status}
          onChange={(event) => update({ status: event.target.value })}
          aria-label="Filter by status"
        >
          <option value="">Any status</option>
          {STATUSES.map((option) => (
            <option key={option.value} value={option.value}>{option.label}</option>
          ))}
        </select>

        <select
          className="field-input filters-select"
          value={currency}
          onChange={(event) => update({ currency: event.target.value })}
          aria-label="Filter by currency"
        >
          <option value="">Any currency</option>
          {CURRENCIES.map((option) => (
            <option key={option.value} value={option.value}>{option.label}</option>
          ))}
        </select>

        <label className="checkbox">
          <input
            type="checkbox"
            checked={needsAction}
            onChange={(event) => update({ needs_action: event.target.checked ? '1' : '' })}
          />
          Needs action
        </label>
      </div>

      <Alert variant="error">{error}</Alert>

      {loading ? (
        <div className="empty-state">Loading&hellip;</div>
      ) : result.items.length === 0 ? (
        <div className="empty-state">No escrows match this view.</div>
      ) : (
        <div className="table-scroll">
          <table className="datatable datatable--grid">
            <thead>
              <tr>
                <th scope="col">Reference</th>
                <th scope="col">Title</th>
                <th scope="col">Buyer</th>
                <th scope="col">Seller</th>
                <th scope="col">Amount</th>
                <th scope="col">Released</th>
                <th scope="col">Status</th>
                <th scope="col">Created</th>
              </tr>
            </thead>
            <tbody>
              {result.items.map((escrow) => (
                <tr key={escrow.id}>
                  <td>
                    <Link to={`/escrows/${escrow.id}`} className="mono">{escrow.reference}</Link>
                    {escrow.pending_transactions > 0 && (
                      <span className="badge badge--review">
                        {escrow.pending_transactions} pending
                      </span>
                    )}
                  </td>
                  <td>{escrow.title}</td>
                  <td className="small">{escrow.buyer || '—'}</td>
                  <td className="small">{escrow.seller || '—'}</td>
                  <td className="nowrap">
                    {formatAmount(escrow.amount)} {escrow.currency_label}
                  </td>
                  <td className="nowrap">{formatAmount(escrow.released_amount)}</td>
                  <td><StatusBadge status={escrow.status} label={escrow.status_label} /></td>
                  <td className="small nowrap">{formatDateTime(escrow.created_at)}</td>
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
  )
}
