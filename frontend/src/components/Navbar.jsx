import { NavLink, Link, useNavigate } from 'react-router-dom'

import NotificationBell from './NotificationBell'
import { useAuth } from '../context/AuthContext'
import { site } from '../config/site'
// Imported rather than referenced by path so Vite fingerprints it and the
// build fails loudly if the file ever goes missing.
import logoUrl from '../../letter-y.png'

function navClass({ isActive }) {
  return isActive ? 'is-active' : undefined
}

export default function Navbar() {
  const { isAuthenticated, isStaff, user, logout } = useAuth()
  const navigate = useNavigate()

  async function handleLogout() {
    await logout()
    navigate('/', { replace: true })
  }

  return (
    <header className="masthead">
      <div className="wrap masthead-inner">
        <Link to="/" className="brand">
          {/* Decorative: the brand name sits next to it, so a screen reader
              announcing the image too would just repeat itself. */}
          <img className="brand-mark" src={logoUrl} alt="" aria-hidden="true" />
          <span className="brand-text">
            <span className="brand-name">{site.name}</span>
            <span className="brand-tag">{site.tagline}</span>
          </span>
        </Link>

        <nav className="nav" aria-label="Main">
          <NavLink to="/" className={navClass} end>
            Home
          </NavLink>

          {isAuthenticated ? (
            <>
              <NavLink to="/dashboard" className={navClass}>
                Dashboard
              </NavLink>
              {isStaff && (
                <NavLink to="/admin" className={navClass}>
                  Admin
                </NavLink>
              )}
              <NotificationBell />
              <span className="nav-user">Hi, {user?.username}</span>
              <button type="button" className="btn--link" onClick={handleLogout}>
                Log out
              </button>
            </>
          ) : (
            <>
              <NavLink to="/login" className={navClass}>
                Login
              </NavLink>
              <NavLink to="/register" className="btn btn--small">
                Get started
              </NavLink>
            </>
          )}
        </nav>
      </div>
    </header>
  )
}
