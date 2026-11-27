import { CURRENCIES, STATUSES } from '../../config/escrow'

/** Search box plus status and currency dropdowns. */
export default function EscrowFilters({ filters, onChange, onReset, resultCount }) {
  function update(key, value) {
    onChange({ ...filters, [key]: value })
  }

  const hasFilters = filters.q || filters.status || filters.currency

  return (
    <div className="filters">
      <div className="filters-row">
        <label className="filters-search">
          <span className="visually-hidden">Search escrows</span>
          <input
            type="search"
            className="field-input"
            placeholder="Search by title, description or reference…"
            value={filters.q}
            onChange={(event) => update('q', event.target.value)}
          />
        </label>

        <select
          className="field-input filters-select"
          value={filters.status}
          onChange={(event) => update('status', event.target.value)}
          aria-label="Filter by status"
        >
          <option value="">Any status</option>
          {STATUSES.map((option) => (
            <option key={option.value} value={option.value}>
              {option.label}
            </option>
          ))}
        </select>

        <select
          className="field-input filters-select"
          value={filters.currency}
          onChange={(event) => update('currency', event.target.value)}
          aria-label="Filter by currency"
        >
          <option value="">Any currency</option>
          {CURRENCIES.map((option) => (
            <option key={option.value} value={option.value}>
              {option.label}
            </option>
          ))}
        </select>
      </div>

      {hasFilters && (
        <div className="filters-footer small muted">
          <span>
            {resultCount} {resultCount === 1 ? 'match' : 'matches'}
          </span>
          <button type="button" className="link-btn" onClick={onReset}>
            Clear filters
          </button>
        </div>
      )}
    </div>
  )
}
