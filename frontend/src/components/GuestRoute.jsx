import { Navigate, Outlet, useSearchParams } from 'react-router-dom'

import { useAuth } from '../context/AuthContext'
import { safeRedirect } from '../utils/redirect'

/** Keeps signed-in users off the login and register pages. */
export default function GuestRoute() {
  const { isAuthenticated, loading } = useAuth()
  const [searchParams] = useSearchParams()

  if (loading) {
    return (
      <div className="wrap section">
        <p className="muted">Loading&hellip;</p>
      </div>
    )
  }

  if (isAuthenticated) {
    // Someone already signed in who opened an invite link still needs to land
    // on the invitation, not the dashboard.
    return <Navigate to={safeRedirect(searchParams.get('next'))} replace />
  }

  return <Outlet />
}
