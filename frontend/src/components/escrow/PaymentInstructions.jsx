import CopyField from './CopyField'
import { formatAmount } from '../../utils/format'

/**
 * What the buyer needs in order to pay.
 *
 * Shown only to the buyer, and only while payment is actually due — the
 * backend withholds this block otherwise. The emphasis on "full amount" and
 * on the network is deliberate: partial sends and wrong-chain transfers are
 * the two ways people lose money here, and neither is recoverable.
 */
export default function PaymentInstructions({ instructions }) {
  if (!instructions) return null

  const { available, ready_to_pay: readyToPay, awaiting_confirmation: awaitingConfirmation } = instructions

  if (awaitingConfirmation) {
    return (
      <div className="pay-panel pay-panel--waiting">
        <h3>Payment reported &mdash; awaiting confirmation</h3>
        <p className="small">
          An Escrow Admin is verifying your transfer. The escrow goes active as soon as it is
          confirmed, and both you and the seller will be notified.
        </p>
        <p className="small muted">
          Verification is manual and usually takes minutes, not hours. If it has been longer,
          contact support quoting this escrow&rsquo;s reference.
        </p>
      </div>
    )
  }

  if (!available) {
    return (
      <div className="pay-panel pay-panel--blocked">
        <h3>Payments unavailable</h3>
        <p className="small">
          No receiving address is configured for {instructions.currency_label} right now.
          <strong> Do not send anything.</strong> Contact support before transferring funds.
        </p>
      </div>
    )
  }

  return (
    <div className={`pay-panel${readyToPay ? '' : ' pay-panel--waiting'}`}>
      <h3>{readyToPay ? 'Send your payment' : 'Your funding address'}</h3>

      {!readyToPay && (
        <p className="small pay-notready">
          <strong>Do not send anything yet.</strong> This is where you will pay once a seller
          joins the escrow &mdash; sending funds before then could pay into an empty escrow.
        </p>
      )}

      <div className="pay-amount">
        <span className="pay-amount-value">
          {formatAmount(instructions.amount_due)} {instructions.currency_label}
        </span>
        <span className="pay-amount-label">Send this exact amount, in full</span>
      </div>

      <div className="pay-network">
        <span className="pay-network-label">Network</span>
        <strong>{instructions.network}</strong>
      </div>

      <CopyField value={instructions.address} label={`${instructions.currency_label} address`} />

      {instructions.memo && (
        <>
          <CopyField value={instructions.memo} label="Memo / tag (required)" />
          <p className="field-hint">
            This transfer will not be credited without the memo.
          </p>
        </>
      )}

      <ul className="pay-rules">
        <li>
          Send the <strong>full amount in one transfer</strong>. Partial payments cannot be
          credited automatically and will delay your escrow.
        </li>
        <li>
          Send only on the <strong>{instructions.network}</strong> network. Funds sent on
          another chain are unrecoverable.
        </li>
        <li>Network fees are paid by you, and must not be deducted from the amount above.</li>
        {readyToPay && (
          <li>
            Once the transfer has left your wallet, use the button below so an Escrow Admin can
            verify it.
          </li>
        )}
      </ul>

      {instructions.extra_instructions && (
        <p className="small muted">{instructions.extra_instructions}</p>
      )}
    </div>
  )
}
