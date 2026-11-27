import { Navigate, Outlet } from 'react-router-dom'

import { useAuth } from '../../context/AuthContext'

/**
 * Gate for the staff area.
 *
 * This is convenience only — the server returns 404 for every admin endpoint
 * to a non-staff caller, so hiding the UI changes nothing about who can
 * actually do anything.
 */
export default function StaffRoute() {
  const { isAuthenticated, isStaff, loading } = useAuth()

  if (loading) {
    return (
      <div className="wrap section">
        <p className="muted">Loading&hellip;</p>
      </div>
    )
  }

  if (!isAuthenticated) return <Navigate to="/login?next=/admin" replace />
  if (!isStaff) return <Navigate to="/dashboard" replace />

  return <Outlet />
}
