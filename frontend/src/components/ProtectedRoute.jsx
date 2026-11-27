import { Navigate, Outlet, useLocation } from 'react-router-dom'

import { useAuth } from '../context/AuthContext'

/** Gate for signed-in-only routes. Sends visitors to login, then back again. */
export default function ProtectedRoute() {
  const { isAuthenticated, loading } = useAuth()
  const location = useLocation()

  // Wait for the stored token to be checked before deciding.
  if (loading) {
    return (
      <div className="wrap section">
        <p className="muted">Loading your account&hellip;</p>
      </div>
    )
  }

  if (!isAuthenticated) {
    return (
      <Navigate
        to="/login"
        state={{ from: `${location.pathname}${location.search}` }}
        replace
      />
    )
  }

  return <Outlet />
}
