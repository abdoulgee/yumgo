/**
 * Escrow vocabulary shared by the forms, filters and badges.
 * Values mirror the backend enums in `app/models/enums.py`.
 */

export const CURRENCIES = [
  { value: 'BTC', label: 'BTC' },
  { value: 'ETH', label: 'ETH' },
  { value: 'USDT_TRC20', label: 'USDT (TRC20)' },
  { value: 'USDT_ERC20', label: 'USDT (ERC20)' },
  { value: 'USDC', label: 'USDC' },
]

export const EXPIRATION_PERIODS = [
  { value: 1, label: '1 Day' },
  { value: 3, label: '3 Days' },
  { value: 7, label: '7 Days' },
  { value: 14, label: '14 Days' },
  { value: 30, label: '30 Days' },
]

export const STATUSES = [
  { value: 'PENDING_SELLER', label: 'Pending Seller' },
  { value: 'WAITING_FUNDING', label: 'Waiting Funding' },
  { value: 'AWAITING_CONFIRMATION', label: 'Awaiting Confirmation' },
  { value: 'ACTIVE', label: 'Escrow Active' },
  { value: 'PARTIALLY_RELEASED', label: '50% Released' },
  { value: 'COMPLETED', label: 'Completed' },
  { value: 'CLOSED', label: 'Closed' },
  { value: 'CANCELLED', label: 'Cancelled' },
  { value: 'EXPIRED', label: 'Expired' },
]

export const TABS = [
  { value: 'all', label: 'My Escrows' },
  { value: 'pending', label: 'Pending' },
  { value: 'completed', label: 'Completed' },
  { value: 'cancelled', label: 'Cancelled' },
]

/** Badge tone per status — greyscale, matched to the site palette. */
export const STATUS_TONE = {
  PENDING_SELLER: 'wait',
  WAITING_FUNDING: 'wait',
  AWAITING_CONFIRMATION: 'review',
  ACTIVE: 'live',
  PARTIALLY_RELEASED: 'live',
  COMPLETED: 'done',
  CLOSED: 'dead',
  CANCELLED: 'dead',
  EXPIRED: 'dead',
}

/** Terminal statuses, where nothing further can happen. */
export const CLOSED_STATUSES = ['COMPLETED', 'CLOSED', 'CANCELLED', 'EXPIRED']

/** What each action button says, and what it does. */
export const ACTION_LABELS = {
  declare_payment: {
    label: "I've sent the full payment",
    confirm:
      'Confirm you have sent the FULL amount to the address shown? An Escrow ' +
      'Admin will verify it before the escrow goes active.',
    hint: 'Only click this after the transfer has actually left your wallet.',
  },
  release_first: {
    label: 'Release first 50%',
    confirm:
      'Record that you have sent the first 50% to the seller?\n\nSend the ' +
      'funds first — this only records the payout. It cannot be undone.',
    hint: 'Send the payout first, then record it here. The rest stays held.',
  },
  release_final: {
    label: 'Release final 50%',
    confirm:
      'Record that you have sent the remaining 50% to the seller?\n\nSend ' +
      'the funds first — this only records the payout. It cannot be undone.',
    hint: 'Pays out the balance and completes the escrow.',
  },
  close: {
    label: 'Close escrow',
    confirm: 'Close this escrow? No further action will be possible.',
    hint: 'Finalises the escrow. Available at any stage, including after completion.',
  },
}

/** Transaction vocabulary, mirroring the backend enums. */
export const TX_KINDS = [
  { value: 'DEPOSIT', label: 'Deposit' },
  { value: 'RELEASE', label: 'Release' },
  { value: 'REFUND', label: 'Refund' },
]

export const TX_STATUSES = [
  { value: 'PENDING', label: 'Pending review' },
  { value: 'CONFIRMED', label: 'Confirmed' },
  { value: 'REJECTED', label: 'Rejected' },
]

export const TX_STATUS_TONE = {
  PENDING: 'review',
  CONFIRMED: 'done',
  REJECTED: 'dead',
}

export const MAX_IMAGE_BYTES = 5 * 1024 * 1024
export const ACCEPTED_IMAGE_TYPES = 'image/png,image/jpeg,image/gif,image/webp'
