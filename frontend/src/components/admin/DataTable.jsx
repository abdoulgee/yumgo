/** Horizontally scrollable table with a loading and empty state. */
export default function DataTable({ columns, rows, loading, empty, renderRow }) {
  if (loading) return <div className="empty-state">Loading&hellip;</div>
  if (!rows?.length) return <div className="empty-state">{empty || 'Nothing to show.'}</div>

  return (
    <div className="table-scroll">
      <table className="datatable datatable--grid">
        <thead>
          <tr>
            {columns.map((column) => (
              <th key={column} scope="col">
                {column}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>{rows.map(renderRow)}</tbody>
      </table>
    </div>
  )
}
