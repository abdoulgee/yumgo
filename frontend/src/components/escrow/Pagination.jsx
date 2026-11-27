/** Previous/next paging with a compact window of page numbers. */
export default function Pagination({ page, pages, total, pageSize, onChange }) {
  if (pages <= 1) return null

  const first = (page - 1) * pageSize + 1
  const last = Math.min(page * pageSize, total)

  // Show at most five numbers, centred on the current page.
  const start = Math.max(1, Math.min(page - 2, pages - 4))
  const numbers = Array.from({ length: Math.min(5, pages) }, (_, index) => start + index).filter(
    (number) => number >= 1 && number <= pages
  )

  return (
    <nav className="pagination" aria-label="Pagination">
      <span className="pagination-summary small muted">
        {first}&ndash;{last} of {total}
      </span>

      <div className="pagination-controls">
        <button
          type="button"
          className="page-btn"
          onClick={() => onChange(page - 1)}
          disabled={page <= 1}
        >
          Previous
        </button>

        {numbers.map((number) => (
          <button
            key={number}
            type="button"
            className={`page-btn${number === page ? ' is-current' : ''}`}
            onClick={() => onChange(number)}
            aria-current={number === page ? 'page' : undefined}
          >
            {number}
          </button>
        ))}

        <button
          type="button"
          className="page-btn"
          onClick={() => onChange(page + 1)}
          disabled={page >= pages}
        >
          Next
        </button>
      </div>
    </nav>
  )
}
