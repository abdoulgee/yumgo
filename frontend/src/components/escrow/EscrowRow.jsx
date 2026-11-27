import { Link } from 'react-router-dom'

import StatusBadge from './StatusBadge'
import { CLOSED_STATUSES } from '../../config/escrow'
import { formatMoney, formatDate, timeRemaining } from '../../utils/format'

/** One escrow in the dashboard list. */
export default function EscrowRow({ escrow }) {
  const isOpen = !CLOSED_STATUSES.includes(escrow.status)

  return (
    <Link to={`/escrows/${escrow.id}`} className="escrow-row">
      <div className="escrow-row-main">
        <div className="escrow-row-head">
          <span className="escrow-row-title">{escrow.title}</span>
          {escrow.unread_count > 0 && (
            <span className="unread-dot" title={`${escrow.unread_count} unread messages`}>
              {escrow.unread_count > 9 ? '9+' : escrow.unread_count}
            </span>
          )}
        </div>

        <div className="escrow-row-meta">
          <span className="mono">{escrow.reference}</span>
          <span aria-hidden="true">·</span>
          <span>You are the {escrow.my_role_label}</span>
          {escrow.counterparty && (
            <>
              <span aria-hidden="true">·</span>
              <span>with {escrow.counterparty}</span>
            </>
          )}
        </div>
      </div>

      <div className="escrow-row-side">
        <div className="escrow-row-amount">
          {formatMoney(escrow.amount, escrow.currency_label)}
        </div>
        <StatusBadge status={escrow.status} label={escrow.status_label} />
        <div className="escrow-row-expiry small muted">
          {isOpen ? timeRemaining(escrow.expires_at) : `Created ${formatDate(escrow.created_at)}`}
        </div>
      </div>
    </Link>
  )
}
