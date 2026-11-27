import { Link } from 'react-router-dom'

/**
 * Renders a <button> normally, or a react-router <Link> when given `to`.
 * `variant`: 'primary' | 'secondary'
 */
export default function Button({
  variant = 'primary',
  block = false,
  to,
  className = '',
  children,
  ...rest
}) {
  const classes = [
    'btn',
    variant === 'secondary' ? 'btn--secondary' : '',
    block ? 'btn--block' : '',
    className,
  ]
    .filter(Boolean)
    .join(' ')

  if (to) {
    return (
      <Link to={to} className={classes} {...rest}>
        {children}
      </Link>
    )
  }

  return (
    <button className={classes} {...rest}>
      {children}
    </button>
  )
}
