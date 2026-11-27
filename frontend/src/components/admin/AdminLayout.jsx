import { NavLink, Outlet } from 'react-router-dom'

import { useAuth } from '../../context/AuthContext'

const SECTIONS = [
  { to: '/admin', label: 'Overview', end: true },
  { to: '/admin/transactions', label: 'Transactions' },
  { to: '/admin/escrows', label: 'Escrows' },
  { to: '/admin/users', label: 'Users' },
  { to: '/admin/moderation', label: 'Chat moderation' },
  { to: '/admin/settings', label: 'Wallet settings' },
  { to: '/admin/audit', label: 'Audit log' },
]

/** Chrome for the staff area: a labelled band plus section navigation. */
export default function AdminLayout() {
  const { user } = useAuth()

  return (
    <div className="section">
      <div className="wrap">
        <div className="admin-head">
          <div>
            <h1>Admin</h1>
            <p className="muted small">
              Signed in as {user?.username} (staff). Every action here is recorded in the
              audit log.
            </p>
          </div>
          <span className="badge badge--live">Staff area</span>
        </div>

        <nav className="admin-nav" aria-label="Admin sections">
          {SECTIONS.map((section) => (
            <NavLink
              key={section.to}
              to={section.to}
              end={section.end}
              className={({ isActive }) => `admin-tab${isActive ? ' is-active' : ''}`}
            >
              {section.label}
            </NavLink>
          ))}
        </nav>

        <Outlet />
      </div>
    </div>
  )
}
