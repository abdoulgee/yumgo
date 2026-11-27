import { formatAmount } from '../../utils/format'

/** Released vs remaining, for an escrow that has been funded. */
export default function PaymentProgress({ payment, currencyLabel, status }) {
  if (!payment) return null

  const total = Number(payment.total) || 0
  const released = Number(payment.released) || 0
  // Only used for the bar's width; every displayed figure comes from the
  // exact decimal strings the server sent, never from these numbers.
  const percent = total > 0 ? Math.min(100, Math.round((released / total) * 100)) : 0

  const isFunded = !['PENDING_SELLER', 'WAITING_FUNDING', 'AWAITING_CONFIRMATION'].includes(
    status
  )

  return (
    <div className="pay-progress">
      <div className="pay-progress-head">
        <span>{isFunded ? 'Released to seller' : 'Held in escrow'}</span>
        <strong>{percent}%</strong>
      </div>

      <div
        className="pay-bar"
        role="progressbar"
        aria-valuenow={percent}
        aria-valuemin={0}
        aria-valuemax={100}
        aria-label="Proportion released to the seller"
      >
        <div className="pay-bar-fill" style={{ width: `${percent}%` }} />
      </div>

      <table className="datatable pay-table">
        <tbody>
          <tr>
            <th scope="row">Escrow total</th>
            <td>
              {formatAmount(payment.total)} {currencyLabel}
            </td>
          </tr>
          <tr>
            <th scope="row">Released</th>
            <td>
              {formatAmount(payment.released)} {currencyLabel}
            </td>
          </tr>
          <tr>
            <th scope="row">Still held</th>
            <td>
              <strong>
                {formatAmount(payment.outstanding)} {currencyLabel}
              </strong>
            </td>
          </tr>
        </tbody>
      </table>
    </div>
  )
}
