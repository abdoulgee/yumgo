/** Inline status message. `variant`: 'error' | 'success' | 'info' */
export default function Alert({ variant = 'info', children }) {
  if (!children) return null

  const classes = ['alert', variant === 'info' ? '' : `alert--${variant}`].filter(Boolean).join(' ')

  return (
    <div className={classes} role={variant === 'error' ? 'alert' : 'status'}>
      {children}
    </div>
  )
}
