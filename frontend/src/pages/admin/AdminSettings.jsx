import { useEffect, useState } from 'react'

import Alert from '../../components/Alert'
import Button from '../../components/Button'
import Panel from '../../components/Panel'
import { api } from '../../api/client'
import { formatDateTime } from '../../utils/format'

/**
 * Receiving wallet addresses.
 *
 * These are what buyers are told to pay, so an error here sends real money to
 * the wrong place. A wallet stays inactive until an address is set, and an
 * inactive wallet blocks payments in that currency rather than showing a
 * blank address to a buyer.
 */
export default function AdminSettings() {
  const [wallets, setWallets] = useState([])
  const [drafts, setDrafts] = useState({})
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [saved, setSaved] = useState('')
  const [busy, setBusy] = useState('')

  useEffect(() => {
    const controller = new AbortController()
    let cancelled = false

    api
      .admin.wallets(controller.signal)
      .then((data) => {
        if (cancelled) return
        setWallets(data)
        setDrafts(Object.fromEntries(data.map((wallet) => [wallet.currency, { ...wallet }])))
      })
      .catch((loadError) => {
        if (!cancelled && loadError.name !== 'AbortError') setError(loadError.message)
      })
      .finally(() => {
        if (!cancelled) setLoading(false)
      })

    return () => {
      cancelled = true
      controller.abort()
    }
  }, [])

  function edit(currency, changes) {
    setDrafts((current) => ({ ...current, [currency]: { ...current[currency], ...changes } }))
  }

  async function save(currency) {
    const draft = drafts[currency]
    setBusy(currency)
    setError('')
    setSaved('')
    try {
      const updated = await api.admin.updateWallet(currency, {
        address: draft.address,
        memo: draft.memo,
        network: draft.network,
        instructions: draft.instructions,
        is_active: draft.is_active,
      })
      setWallets((current) =>
        current.map((wallet) => (wallet.currency === currency ? updated : wallet))
      )
      setDrafts((current) => ({ ...current, [currency]: { ...updated } }))
      setSaved(`${updated.currency_label} saved.`)
    } catch (saveError) {
      setError(saveError.message)
    } finally {
      setBusy('')
    }
  }

  if (loading) return <div className="empty-state">Loading wallet settings&hellip;</div>

  return (
    <>
      <Alert variant="error">{error}</Alert>
      <Alert variant="success">{saved}</Alert>

      <Panel title="Receiving addresses">
        <p className="small muted">
          Buyers are shown the address for their escrow&rsquo;s currency. A currency with no
          active address cannot be paid into &mdash; buyers are told payments are unavailable
          rather than being shown a blank field.
        </p>
        <Alert variant="info">
          This build performs no on-chain operations. These are placeholder addresses; nothing
          verifies that funds arrive except a member of staff looking.
        </Alert>
      </Panel>

      {wallets.map((wallet) => {
        const draft = drafts[wallet.currency] || wallet
        return (
          <Panel key={wallet.currency} title={wallet.currency_label}>
            <div className="field">
              <label className="field-label" htmlFor={`addr-${wallet.currency}`}>
                Address
              </label>
              <input
                id={`addr-${wallet.currency}`}
                className="field-input mono"
                value={draft.address}
                onChange={(event) => edit(wallet.currency, { address: event.target.value })}
                placeholder="Not configured"
              />
              <div className="field-hint">
                Letters, numbers, &lsquo;:&rsquo;, &lsquo;_&rsquo; and &lsquo;-&rsquo; only.
              </div>
            </div>

            <div className="field-pair">
              <div className="field">
                <label className="field-label" htmlFor={`net-${wallet.currency}`}>
                  Network shown to buyers
                </label>
                <input
                  id={`net-${wallet.currency}`}
                  className="field-input"
                  value={draft.network}
                  onChange={(event) => edit(wallet.currency, { network: event.target.value })}
                />
              </div>

              <div className="field">
                <label className="field-label" htmlFor={`memo-${wallet.currency}`}>
                  Memo / tag
                </label>
                <input
                  id={`memo-${wallet.currency}`}
                  className="field-input mono"
                  value={draft.memo}
                  onChange={(event) => edit(wallet.currency, { memo: event.target.value })}
                  placeholder="Optional"
                />
              </div>
            </div>

            <div className="field">
              <label className="field-label" htmlFor={`inst-${wallet.currency}`}>
                Extra instructions
              </label>
              <textarea
                id={`inst-${wallet.currency}`}
                className="field-input"
                rows={2}
                value={draft.instructions}
                onChange={(event) =>
                  edit(wallet.currency, { instructions: event.target.value })
                }
                placeholder="Shown to the buyer under the address."
              />
            </div>

            <label className="checkbox">
              <input
                type="checkbox"
                checked={draft.is_active}
                onChange={(event) =>
                  edit(wallet.currency, { is_active: event.target.checked })
                }
              />
              Accept payments in {wallet.currency_label}
            </label>

            <div className="admin-actions">
              <Button onClick={() => save(wallet.currency)} disabled={busy === wallet.currency}>
                {busy === wallet.currency ? 'Saving…' : 'Save'}
              </Button>
              <span className="small muted">
                {wallet.updated_by
                  ? `Last changed by ${wallet.updated_by}, ${formatDateTime(wallet.updated_at)}`
                  : 'Never configured'}
              </span>
            </div>
          </Panel>
        )
      })}
    </>
  )
}
