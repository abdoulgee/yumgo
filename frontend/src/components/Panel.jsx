/** Bordered content box with an optional gradient header. */
export default function Panel({ title, narrow = false, className = '', children }) {
  const classes = ['panel', narrow ? 'panel--narrow' : '', className].filter(Boolean).join(' ')

  return (
    <div className={classes}>
      {title && <div className="panel-head">{title}</div>}
      <div className="panel-body">{children}</div>
    </div>
  )
}
