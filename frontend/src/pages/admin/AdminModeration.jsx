import { useState } from 'react'
import { Link, useSearchParams } from 'react-router-dom'

import Alert from '../../components/Alert'
import Button from '../../components/Button'
import Panel from '../../components/Panel'
import Pagination from '../../components/escrow/Pagination'
import { api } from '../../api/client'
import { useAdminList } from '../../hooks/useAdminList'
import { formatDateTime } from '../../utils/format'

const PAGE_SIZE = 25

/**
 * Chat moderation.
 *
 * Hiding withholds a message from the parties; it never deletes the row. The
 * transcript is evidence in a dispute, so the record of what was said has to
 * survive the decision to stop showing it.
 */
export default function AdminModeration() {
  const [searchParams, setSearchParams] = useSearchParams()
  const q = searchParams.get('q') || ''
  const hiddenOnly = searchParams.get('hidden') === '1'
  const page = Number(searchParams.get('page')) || 1

  const [busy, setBusy] = useState('')
  const [actionError, setActionError] = useState('')

  const { result, loading, error, reload } = useAdminList(
    api.admin.messages,
    { q, hidden_only: hiddenOnly, page, page_size: PAGE_SIZE },
    [q, hiddenOnly, page]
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

  async function run(id, work) {
    setBusy(id)
    setActionError('')
    try {
      await work()
      reload()
    } catch (runError) {
      setActionError(runError.message)
    } finally {
      setBusy('')
    }
  }

  function hide(message) {
    const reason = window.prompt('Why is this message being hidden?')
    if (!reason?.trim()) return
    run(message.id, () => api.admin.hideMessage(message.id, reason))
  }

  return (
    <Panel title="Chat moderation">
      <div className="filters-row">
        <label className="filters-search">
          <span className="visually-hidden">Search messages</span>
          <input
            type="search"
            className="field-input"
            placeholder="Search message text…"
            defaultValue={q}
            onKeyDown={(event) => {
              if (event.key === 'Enter') update({ q: event.target.value })
            }}
            onBlur={(event) => update({ q: event.target.value })}
          />
        </label>

        <label className="checkbox">
          <input
            type="checkbox"
            checked={hiddenOnly}
            onChange={(event) => update({ hidden: event.target.checked ? '1' : '' })}
          />
          Hidden only
        </label>
      </div>

      <Alert variant="error">{error || actionError}</Alert>

      {loading ? (
        <div className="empty-state">Loading&hellip;</div>
      ) : result.items.length === 0 ? (
        <div className="empty-state">No messages match this view.</div>
      ) : (
        <ul className="moderation-list">
          {result.items.map((message) => (
            <li key={message.id} className={message.is_hidden ? 'is-hidden' : undefined}>
              <div className="moderation-meta small muted">
                <Link to={`/escrows/${message.escrow_id}`} className="mono">
                  {message.escrow_reference}
                </Link>
                <span aria-hidden="true">·</span>
                <span>
                  {message.sender || 'System'}
                  {message.sender_role_label && ` (${message.sender_role_label})`}
                </span>
                <span aria-hidden="true">·</span>
                <span>{formatDateTime(message.created_at)}</span>
                {message.kind === 'IMAGE' && <span className="badge badge--wait">Image</span>}
                {message.is_hidden && <span className="badge badge--dead">Hidden</span>}
              </div>

              <div className="moderation-body">{message.body || <em>(image only)</em>}</div>

              {message.is_hidden && message.hidden_reason && (
                <div className="small muted">
                  Hidden by {message.hidden_by}: {message.hidden_reason}
                </div>
              )}

              {message.kind !== 'SYSTEM' && (
                <div className="admin-actions admin-actions--tight">
                  {message.is_hidden ? (
                    <Button
                      variant="secondary"
                      className="btn--small"
                      onClick={() => run(message.id, () => api.admin.restoreMessage(message.id))}
                      disabled={busy === message.id}
                    >
                      Restore
                    </Button>
                  ) : (
                    <Button
                      variant="secondary"
                      className="btn--small"
                      onClick={() => hide(message)}
                      disabled={busy === message.id}
                    >
                      Hide
                    </Button>
                  )}
                </div>
              )}
            </li>
          ))}
        </ul>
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
