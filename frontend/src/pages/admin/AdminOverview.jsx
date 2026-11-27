import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'

import Alert from '../../components/Alert'
import Panel from '../../components/Panel'
import { api } from '../../api/client'
import { formatAmount } from '../../utils/format'

function Stat({ value, label, tone }) {
  return (
    <div className={`stat${tone ? ` stat--${tone}` : ''}`}>
      <div className="stat-value">{value}</div>
      <div className="stat-label">{label}</div>
    </div>
  )
}

export default function AdminOverview() {
  const [stats, setStats] = useState(null)
  const [error, setError] = useState('')
  const [loading, setLoading] = useState(true)

  useEffect(() => {
    const controller = new AbortController()
    let cancelled = false

    api
      .admin.stats(controller.signal)
      .then((data) => {
        if (!cancelled) setStats(data)
      })
      .catch((statsError) => {
        if (!cancelled && statsError.name !== 'AbortError') setError(statsError.message)
      })
      .finally(() => {
        if (!cancelled) setLoading(false)
      })

    return () => {
      cancelled = true
      controller.abort()
    }
  }, [])

  if (loading) return <div className="empty-state">Loading statistics&hellip;</div>
  if (error) return <Alert variant="error">{error}</Alert>
  if (!stats) return null

  const queue = stats.deposits_pending + stats.releases_pending

  return (
    <>
      {/* The work queue comes first — it is the reason to open this page. */}
      <Panel title="Needs your attention">
        {queue === 0 ? (
          <div className="empty-state small">
            Nothing waiting. Deposits and releases appear here as they are reported.
          </div>
        ) : (
          <div className="stats stats--2">
            <Link to="/admin/transactions?status=PENDING&kind=DEPOSIT" className="stat-link">
              <Stat
                value={stats.deposits_pending}
                label="Deposits to confirm"
                tone={stats.deposits_pending ? 'alert' : undefined}
              />
            </Link>
            <Link to="/admin/transactions?status=PENDING&kind=RELEASE" className="stat-link">
              <Stat
                value={stats.releases_pending}
                label="Releases to send"
                tone={stats.releases_pending ? 'alert' : undefined}
              />
            </Link>
          </div>
        )}
      </Panel>

      <div className="admin-grid">
        <Panel title="Escrows">
          <div className="stats stats--4">
            <Stat value={stats.escrows_total} label="Total" />
            <Stat value={stats.escrows_open} label="Open" />
            <Stat value={stats.escrows_completed} label="Completed" />
            <Stat value={stats.escrows_cancelled} label="Closed early" />
          </div>

          <table className="datatable" style={{ marginTop: '12px' }}>
            <tbody>
              {Object.entries(stats.status_breakdown).map(([label, count]) => (
                <tr key={label}>
                  <th scope="row">{label}</th>
                  <td>{count}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </Panel>

        <Panel title="Users">
          <div className="stats stats--4">
            <Stat value={stats.users_total} label="Total" />
            <Stat value={stats.users_new_7d} label="New (7d)" />
            <Stat value={stats.users_active_30d} label="Active (30d)" />
            <Stat value={stats.staff_total} label="Staff" />
          </div>
        </Panel>
      </div>

      <Panel title="Value by currency">
        {stats.volume.length === 0 ? (
          <div className="empty-state small">No escrows yet.</div>
        ) : (
          <div className="table-scroll">
            <table className="datatable datatable--grid">
              <thead>
                <tr>
                  <th scope="col">Currency</th>
                  <th scope="col">Held in escrow</th>
                  <th scope="col">Released</th>
                  <th scope="col">Escrows</th>
                </tr>
              </thead>
              <tbody>
                {stats.volume.map((row) => (
                  <tr key={row.currency}>
                    <td>{row.currency_label}</td>
                    <td className="nowrap">
                      <strong>{formatAmount(row.held)}</strong>
                    </td>
                    <td className="nowrap">{formatAmount(row.released)}</td>
                    <td>{row.escrow_count}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
        <p className="field-hint">
          &ldquo;Held&rdquo; is what the platform owes across open escrows. It should match the
          balance of the receiving wallets.
        </p>
      </Panel>

      <Panel title="Chat">
        <div className="stats stats--2">
          <Stat value={stats.messages_total} label="Messages" />
          <Stat value={stats.messages_hidden} label="Hidden by staff" />
        </div>
      </Panel>
    </>
  )
}
