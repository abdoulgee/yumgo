import { useState } from 'react'
import { useSearchParams } from 'react-router-dom'

import Alert from '../../components/Alert'
import Button from '../../components/Button'
import Panel from '../../components/Panel'
import Pagination from '../../components/escrow/Pagination'
import { api } from '../../api/client'
import { useAdminList } from '../../hooks/useAdminList'
import { formatDateTime } from '../../utils/format'

const PAGE_SIZE = 25

const STATUS_FILTERS = [
  { value: '', label: 'All users' },
  { value: 'active', label: 'Active' },
  { value: 'suspended', label: 'Suspended' },
  { value: 'staff', label: 'Staff' },
]

export default function AdminUsers() {
  const [searchParams, setSearchParams] = useSearchParams()
  const q = searchParams.get('q') || ''
  const status = searchParams.get('status') || ''
  const page = Number(searchParams.get('page')) || 1

  const [busy, setBusy] = useState(0)
  const [actionError, setActionError] = useState('')

  const { result, loading, error, reload } = useAdminList(
    api.admin.users,
    { q, status, page, page_size: PAGE_SIZE },
    [q, status, page]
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

  async function run(userId, work) {
    setBusy(userId)
    setActionError('')
    try {
      await work()
      reload()
    } catch (runError) {
      setActionError(runError.message)
    } finally {
      setBusy(0)
    }
  }

  function suspend(user) {
    const reason = window.prompt(
      `Suspend ${user.username}? They will be signed out everywhere.\n\nReason:`
    )
    if (!reason?.trim()) return
    run(user.id, () => api.admin.suspendUser(user.id, reason))
  }

  return (
    <Panel title="Users">
      <div className="filters-row">
        <label className="filters-search">
          <span className="visually-hidden">Search users</span>
          <input
            type="search"
            className="field-input"
            placeholder="Search by username or email…"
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
          aria-label="Filter users"
        >
          {STATUS_FILTERS.map((option) => (
            <option key={option.value} value={option.value}>
              {option.label}
            </option>
          ))}
        </select>
      </div>

      <Alert variant="error">{error || actionError}</Alert>

      {loading ? (
        <div className="empty-state">Loading&hellip;</div>
      ) : result.items.length === 0 ? (
        <div className="empty-state">No users match this view.</div>
      ) : (
        <div className="table-scroll">
          <table className="datatable datatable--grid">
            <thead>
              <tr>
                <th scope="col">User</th>
                <th scope="col">Email</th>
                <th scope="col">Escrows</th>
                <th scope="col">Joined</th>
                <th scope="col">Last seen</th>
                <th scope="col">Status</th>
                <th scope="col"><span className="visually-hidden">Actions</span></th>
              </tr>
            </thead>
            <tbody>
              {result.items.map((user) => (
                <tr key={user.id}>
                  <td>
                    <strong>{user.username}</strong>
                    {user.is_staff && <span className="badge badge--live">Staff</span>}
                  </td>
                  <td className="small">{user.email}</td>
                  <td>{user.escrow_count}</td>
                  <td className="small nowrap">{formatDateTime(user.created_at)}</td>
                  <td className="small nowrap">
                    {user.last_login_at ? formatDateTime(user.last_login_at) : '—'}
                  </td>
                  <td>
                    {user.is_active ? (
                      <span className="badge badge--done">Active</span>
                    ) : (
                      <>
                        <span className="badge badge--dead">Suspended</span>
                        {user.suspended_reason && (
                          <div className="small muted">{user.suspended_reason}</div>
                        )}
                      </>
                    )}
                  </td>
                  <td>
                    <div className="admin-actions admin-actions--tight">
                      {user.is_active ? (
                        <Button
                          variant="secondary"
                          className="btn--small"
                          onClick={() => suspend(user)}
                          disabled={busy === user.id}
                        >
                          Suspend
                        </Button>
                      ) : (
                        <Button
                          variant="secondary"
                          className="btn--small"
                          onClick={() => run(user.id, () => api.admin.reinstateUser(user.id))}
                          disabled={busy === user.id}
                        >
                          Reinstate
                        </Button>
                      )}
                      <Button
                        variant="secondary"
                        className="btn--small"
                        onClick={() =>
                          run(user.id, () => api.admin.setStaff(user.id, !user.is_staff))
                        }
                        disabled={busy === user.id}
                      >
                        {user.is_staff ? 'Revoke staff' : 'Make staff'}
                      </Button>
                    </div>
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
  )
}
