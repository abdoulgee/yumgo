import { TX_STATUS_TONE } from '../../config/escrow'
import { formatAmount, formatDateTime } from '../../utils/format'

/** The escrow's payment ledger. Both parties see it — that is the point. */
export default function TransactionTable({ transactions, showEscrow = false }) {
  if (!transactions?.length) {
    return <div className="empty-state small">No payments recorded yet.</div>
  }

  return (
    <div className="table-scroll">
      <table className="datatable datatable--grid">
        <thead>
          <tr>
            <th scope="col">Reference</th>
            {showEscrow && <th scope="col">Escrow</th>}
            <th scope="col">Type</th>
            <th scope="col">Amount</th>
            <th scope="col">Status</th>
            <th scope="col">Date</th>
          </tr>
        </thead>
        <tbody>
          {transactions.map((tx) => (
            <tr key={tx.id}>
              <td className="mono">{tx.reference}</td>
              {showEscrow && <td className="mono">{tx.escrow_reference}</td>}
              <td>
                {tx.kind_label}
                {tx.stage !== 'FULL' && (
                  <span className="small muted"> &middot; {tx.stage_label}</span>
                )}
              </td>
              <td className="nowrap">
                {formatAmount(tx.amount)} {tx.currency_label}
              </td>
              <td>
                <span className={`badge badge--${TX_STATUS_TONE[tx.status] || 'wait'}`}>
                  {tx.status_label}
                </span>
                {tx.review_note && <div className="small muted">{tx.review_note}</div>}
              </td>
              <td className="small nowrap">{formatDateTime(tx.created_at)}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}
