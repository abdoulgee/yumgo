import { useSearchParams } from 'react-router-dom'

import Alert from '../../components/Alert'
import Panel from '../../components/Panel'
import Pagination from '../../components/escrow/Pagination'
import { api } from '../../api/client'
import { useAdminList } from '../../hooks/useAdminList'
import { formatDateTime } from '../../utils/format'

const PAGE_SIZE = 25

const ACTIONS = [
  'CONFIRM_DEPOSIT', 'REJECT_DEPOSIT', 'CONFIRM_RELEASE', 'REJECT_RELEASE',
  'CANCEL_ESCROW', 'UPDATE_WALLET', 'HIDE_MESSAGE', 'RESTORE_MESSAGE',
  'SUSPEND_USER', 'REINSTATE_USER', 'GRANT_STAFF', 'REVOKE_STAFF',
]

export default function AdminAudit() {
  const [searchParams, setSearchParams] = useSearchParams()
  const q = searchParams.get('q') || ''
  const action = searchParams.get('action') || ''
  const page = Number(searchParams.get('page')) || 1

  const { result, loading, error } = useAdminList(
    api.admin.audit,
    { q, action, page, page_size: PAGE_SIZE },
    [q, action, page]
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
    <Panel title="Audit log">
      <p className="small muted">
        Append-only. Every staff action is recorded here and nothing in this table is ever
        edited or removed.
      </p>

      <div className="filters-row">
        <label className="filters-search">
          <span className="visually-hidden">Search the audit log</span>
          <input
            type="search"
            className="field-input"
            placeholder="Search summaries…"
            defaultValue={q}
            onKeyDown={(event) => {
              if (event.key === 'Enter') update({ q: event.target.value })
            }}
            onBlur={(event) => update({ q: event.target.value })}
          />
        </label>

        <select
          className="field-input filters-select"
          value={action}
          onChange={(event) => update({ action: event.target.value })}
          aria-label="Filter by action"
        >
          <option value="">Any action</option>
          {ACTIONS.map((value) => (
            <option key={value} value={value}>
              {value.replace(/_/g, ' ').toLowerCase()}
            </option>
          ))}
        </select>
      </div>

      <Alert variant="error">{error}</Alert>

      {loading ? (
        <div className="empty-state">Loading&hellip;</div>
      ) : result.items.length === 0 ? (
        <div className="empty-state">No entries match this view.</div>
      ) : (
        <div className="table-scroll">
          <table className="datatable datatable--grid">
            <thead>
              <tr>
                <th scope="col">When</th>
                <th scope="col">Who</th>
                <th scope="col">Action</th>
                <th scope="col">Target</th>
                <th scope="col">Summary</th>
                <th scope="col">IP</th>
              </tr>
            </thead>
            <tbody>
              {result.items.map((entry) => (
                <tr key={entry.id}>
                  <td className="small nowrap">{formatDateTime(entry.created_at)}</td>
                  <td>{entry.actor || 'System'}</td>
                  <td className="nowrap">{entry.action_label}</td>
                  <td className="small mono">{entry.target_type}</td>
                  <td className="small">{entry.summary}</td>
                  <td className="small mono">{entry.ip_address || '—'}</td>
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
