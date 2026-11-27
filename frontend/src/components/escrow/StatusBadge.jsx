import { STATUS_TONE } from '../../config/escrow'

/** Small greyscale pill showing an escrow's status. */
export default function StatusBadge({ status, label }) {
  const tone = STATUS_TONE[status] || 'wait'
  return <span className={`badge badge--${tone}`}>{label || status}</span>
}
